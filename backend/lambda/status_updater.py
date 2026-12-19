"""Runs when AWS Batch reports a job state change, and saves the new status and results."""
import json
import os
import re

import boto3
from botocore.exceptions import ClientError

from common import COMPLETED, FAILED, QUEUED, REGION, RUNNING, emit_metric, jobs_table, now_iso

JOB_NAME = re.compile(r"^(fastqc|fastp|blast|phylo)-([0-9a-f]{32})$")
EXIT_INVALID_INPUT = 65
NOT_FASTQ = "The file is not valid FASTQ. Please check it and try again."
INVALID_INPUT = {
    "fastqc": NOT_FASTQ,
    "fastp": NOT_FASTQ,
    "blast": "The file is not valid nucleotide FASTA. Please check it and try again.",
    "phylo": "A tree needs a nucleotide FASTA file with 3 to 50 sequences, each up to 35,000 bases "
             "and 300,000 in total.",
}


def handler(event, _context):
    detail = event["detail"]
    match = JOB_NAME.match(detail.get("jobName", ""))
    if not match:
        return
    analysis_type, job_id = match.groups()

    if detail["status"] == "RUNNING":
        save(job_id, {"status": RUNNING}, allowed=[QUEUED])
    elif detail["status"] == "SUCCEEDED":
        files, summary = read_results(job_id)
        if save(job_id, {"status": COMPLETED, "files": files, "summaryJson": summary}, [QUEUED, RUNNING]):
            emit_metric("JobsSucceeded")
            if detail.get("startedAt") and detail.get("stoppedAt"):
                emit_metric("JobDuration", (detail["stoppedAt"] - detail["startedAt"]) / 1000, "Seconds")
    elif detail["status"] == "FAILED":
        message = explain_failure(detail, analysis_type)
        if save(job_id, {"status": FAILED, "errorMessage": message}, [QUEUED, RUNNING]):
            emit_metric("JobsFailed")


def save(job_id, values, allowed):
    """Update the job unless it has already moved past this state. Events can arrive out of order."""
    values = {**{k: v for k, v in values.items() if v is not None}, "updatedAt": now_iso()}
    names = {f"#{key}": key for key in values}
    names["#status"] = "status"
    data = {f":{key}": value for key, value in values.items()}
    data.update({f":allowed{i}": state for i, state in enumerate(allowed)})
    options = ", ".join(f":allowed{i}" for i in range(len(allowed)))
    try:
        jobs_table().update_item(
            Key={"jobId": job_id},
            UpdateExpression="SET " + ", ".join(f"#{key} = :{key}" for key in values),
            ConditionExpression=f"#status IN ({options})",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=data,
        )
        return True
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def read_results(job_id):
    s3 = boto3.client("s3", region_name=REGION)
    bucket, prefix = os.environ["RESULTS_BUCKET"], f"results/{job_id}/"
    files, summary = [], None
    for item in s3.list_objects_v2(Bucket=bucket, Prefix=prefix).get("Contents", []):
        name = item["Key"][len(prefix):]
        if name == "summary.json":
            summary = json.dumps(json.loads(s3.get_object(Bucket=bucket, Key=item["Key"])["Body"].read()))
        else:
            files.append({"name": name, "size": item["Size"]})
    return files, summary


def explain_failure(detail, analysis_type):
    if (detail.get("container") or {}).get("exitCode") == EXIT_INVALID_INPUT:
        return INVALID_INPUT[analysis_type]
    if "timeout" in (detail.get("statusReason") or "").lower():
        return "The analysis took too long for this demo. Please try a smaller file."
    return "The analysis failed. Please try again or use one of the sample files."
