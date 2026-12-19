"""Runs when a file lands in the uploads bucket, and starts the matching AWS Batch job."""
import os
import re
import urllib.parse

import boto3
from botocore.exceptions import ClientError

from common import AWAITING_UPLOAD, FAILED, QUEUED, REGION, emit_metric, jobs_table, now_iso

UPLOAD_KEY = re.compile(r"^uploads/([0-9a-f]{32})/input\.(fasta|fastq|fastq\.gz)$")


def handler(event, _context):
    for record in event.get("Records", []):
        start_job(urllib.parse.unquote_plus(record["s3"]["object"]["key"]))


def start_job(key):
    match = UPLOAD_KEY.match(key)
    if not match:
        print(f"Ignoring unexpected key {key}")
        return
    job_id = match.group(1)
    table = jobs_table()

    try:
        # Only the first upload moves the job on, so repeat events cannot start it twice.
        job = table.update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET #s = :queued, updatedAt = :now",
            ConditionExpression="#s = :awaiting AND s3Key = :key",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":queued": QUEUED, ":awaiting": AWAITING_UPLOAD, ":key": key, ":now": now_iso(),
            },
            ReturnValues="ALL_NEW",
        )["Attributes"]
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            print(f"Job {job_id} was already started or does not exist")
            return
        raise

    analysis_type = job["analysisType"]
    try:
        batch_job = boto3.client("batch", region_name=REGION).submit_job(
            jobName=f"{analysis_type}-{job_id}",
            jobQueue=os.environ["JOB_QUEUE"],
            jobDefinition=os.environ[f"{analysis_type.upper()}_JOB_DEFINITION"],
            containerOverrides={"environment": [
                {"name": "JOB_ID", "value": job_id},
                {"name": "INPUT_KEY", "value": key},
            ]},
        )
    except Exception as error:
        print(f"ERROR could not submit {job_id}: {type(error).__name__}: {error}")
        table.update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET #s = :failed, errorMessage = :message, updatedAt = :now",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":failed": FAILED,
                ":message": "The analysis could not be started. Please try again.",
                ":now": now_iso(),
            },
        )
        emit_metric("JobsFailed")
        return

    emit_metric("JobsSubmitted")
    print(f"Submitted {analysis_type} job {job_id} as Batch job {batch_job['jobId']}")
