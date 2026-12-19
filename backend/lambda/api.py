"""HTTP API: create jobs, fetch from NCBI, read job status, and create download links."""
import base64
import json
import os
import re
import time
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

import ncbi
from common import AWAITING_UPLOAD, COMPLETED, EXTENSIONS, REGION, input_key, jobs_table, now_iso

UPLOAD_LINK_SECONDS = 300
DOWNLOAD_LINK_SECONDS = 900
JOB_ID = re.compile(r"^[0-9a-f]{32}$")
PUBLIC_FIELDS = (
    "jobId", "fileName", "analysisType", "source", "accessionId", "status",
    "errorMessage", "createdAt", "updatedAt", "files",
)


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def s3_client():
    # The regional address matters: the global one redirects, and browsers block redirected uploads.
    return boto3.client(
        "s3",
        region_name=REGION,
        endpoint_url=f"https://s3.{REGION}.amazonaws.com",
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )


def handler(event, _context):
    routes = {
        "GET /health": health,
        "POST /jobs": create_upload_job,
        "POST /jobs/ncbi": create_ncbi_job,
        "GET /jobs/{jobId}": get_job,
        "GET /jobs/{jobId}/files/{name}": get_file_link,
    }
    route = routes.get(event.get("routeKey"))
    if route is None:
        return respond(404, {"error": "Not found"})
    try:
        status, body = route(event)
        return respond(status, body)
    except (ApiError, ncbi.NcbiError) as error:
        return respond(error.status, {"error": str(error)})
    except Exception as error:  # Log the details, but never show them to visitors.
        print(f"ERROR {event.get('routeKey')}: {type(error).__name__}: {error}")
        return respond(500, {"error": "Something went wrong on our side. Please try again."})


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(body, default=int),
    }


def health(_event):
    return 200, {"status": "ok"}


def create_upload_job(event):
    body = read_json(event)
    analysis_type = str(body.get("analysisType", "")).lower()
    file_name = clean_file_name(body.get("fileName"))
    if analysis_type not in EXTENSIONS:
        raise ApiError(f"analysisType must be one of: {', '.join(EXTENSIONS)}")
    if not file_name.lower().endswith(EXTENSIONS[analysis_type]):
        raise ApiError(f"This analysis accepts: {', '.join(EXTENSIONS[analysis_type])}")

    take_daily_slot()
    job = save_new_job(analysis_type, file_name, "upload")
    max_bytes = int(os.environ["MAX_UPLOAD_BYTES"])
    upload = s3_client().generate_presigned_post(
        Bucket=os.environ["UPLOADS_BUCKET"],
        Key=job["s3Key"],
        Fields={"Content-Type": "application/octet-stream"},
        Conditions=[
            {"Content-Type": "application/octet-stream"},
            ["content-length-range", 1, max_bytes],
        ],
        ExpiresIn=UPLOAD_LINK_SECONDS,
    )
    return 201, {**public_job(job), "upload": upload, "maxUploadBytes": max_bytes}


def create_ncbi_job(event):
    accession = ncbi.normalise_accession(read_json(event).get("accessionId"))
    take_daily_slot()
    fasta = ncbi.fetch_fasta(accession, int(os.environ["MAX_NCBI_BYTES"]))
    job = save_new_job("blast", f"{accession}.fasta", "ncbi", accession)
    # Saving the file starts the analysis, exactly like a browser upload.
    s3_client().put_object(
        Bucket=os.environ["UPLOADS_BUCKET"], Key=job["s3Key"], Body=fasta, ContentType="text/plain"
    )
    return 201, public_job(job)


def get_job(event):
    return 200, public_job(load_job(event))


def get_file_link(event):
    job = load_job(event)
    name = event["pathParameters"].get("name", "")
    # Only files recorded for this job can be downloaded.
    if job["status"] != COMPLETED or name not in [f["name"] for f in job.get("files", [])]:
        raise ApiError("File not found", 404)
    disposition = "inline" if name.endswith(".html") else f'attachment; filename="{name}"'
    url = s3_client().generate_presigned_url(
        "get_object",
        Params={
            "Bucket": os.environ["RESULTS_BUCKET"],
            "Key": f"results/{job['jobId']}/{name}",
            "ResponseContentDisposition": disposition,
        },
        ExpiresIn=DOWNLOAD_LINK_SECONDS,
    )
    return 200, {"downloadUrl": url, "expiresInSeconds": DOWNLOAD_LINK_SECONDS}


def read_json(event):
    raw = event.get("body") or "{}"
    try:
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw)
        body = json.loads(raw)
    except ValueError as error:
        raise ApiError("The request body must be JSON.") from error
    if not isinstance(body, dict):
        raise ApiError("The request body must be a JSON object.")
    return body


def clean_file_name(raw):
    """Keep a short, harmless name for display."""
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", str(raw or "").replace("\\", "/").split("/")[-1]).strip()
    if not name:
        raise ApiError("fileName is required.")
    return name[-100:]


def take_daily_slot():
    """Count today's jobs and stop at the limit, so a public demo cannot run up a bill."""
    day = now_iso()[:10]
    try:
        jobs_table().update_item(
            Key={"jobId": f"quota#{day}"},
            UpdateExpression="ADD jobCount :one SET expiresAt = :expires",
            ConditionExpression="attribute_not_exists(jobCount) OR jobCount < :limit",
            ExpressionAttributeValues={
                ":one": 1,
                ":limit": int(os.environ["DAILY_JOB_LIMIT"]),
                ":expires": int(time.time()) + 2 * 86400,
            },
        )
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise ApiError("The demo has reached today's job limit. Please come back tomorrow.", 429) from error
        raise


def save_new_job(analysis_type, file_name, source, accession=None):
    job_id = uuid.uuid4().hex
    created = now_iso()
    job = {
        "jobId": job_id,
        "fileName": file_name,
        "analysisType": analysis_type,
        "source": source,
        "status": AWAITING_UPLOAD,
        "s3Key": input_key(job_id, analysis_type, file_name),
        "createdAt": created,
        "updatedAt": created,
        "expiresAt": int(time.time()) + int(os.environ["RETENTION_DAYS"]) * 86400,
    }
    if accession:
        job["accessionId"] = accession
    jobs_table().put_item(Item=job)
    return job


def load_job(event):
    job_id = (event.get("pathParameters") or {}).get("jobId", "")
    if not JOB_ID.match(job_id):
        raise ApiError("Job not found", 404)
    job = jobs_table().get_item(Key={"jobId": job_id}).get("Item")
    if not job:
        raise ApiError("Job not found", 404)
    return job


def public_job(job):
    result = {field: job[field] for field in PUBLIC_FIELDS if field in job}
    if job.get("summaryJson"):
        result["summary"] = json.loads(job["summaryJson"])
    return result
