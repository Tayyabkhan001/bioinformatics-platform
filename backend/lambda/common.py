"""Shared helpers for the three Lambda functions."""
import json
import os
from datetime import datetime, timezone

import boto3

REGION = os.environ.get("AWS_REGION", "ap-southeast-2")

AWAITING_UPLOAD = "AWAITING_UPLOAD"
QUEUED = "QUEUED"
RUNNING = "RUNNING"
COMPLETED = "COMPLETED"
FAILED = "FAILED"

# Accepted file endings for each analysis, longest first so ".fastq.gz" wins over ".gz".
FASTQ = (".fastq.gz", ".fq.gz", ".fastq", ".fq")
FASTA = (".fasta", ".fna", ".fas", ".fa")
EXTENSIONS = {"fastqc": FASTQ, "fastp": FASTQ, "blast": FASTA, "phylo": FASTA}


def jobs_table():
    return boto3.resource("dynamodb", region_name=REGION).Table(os.environ["JOBS_TABLE"])


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def input_key(job_id, analysis_type, file_name):
    """Build the S3 key from safe parts only. The user's file name never becomes part of it."""
    if EXTENSIONS[analysis_type] == FASTA:
        return f"uploads/{job_id}/input.fasta"
    suffix = ".fastq.gz" if file_name.lower().endswith(".gz") else ".fastq"
    return f"uploads/{job_id}/input{suffix}"


def emit_metric(name, value=1, unit="Count"):
    """Write a CloudWatch metric through the log stream (Embedded Metric Format)."""
    print(json.dumps({
        "_aws": {
            "Timestamp": int(datetime.now(timezone.utc).timestamp() * 1000),
            "CloudWatchMetrics": [{
                "Namespace": os.environ.get("METRIC_NAMESPACE", "BioPlatform"),
                "Dimensions": [[]],
                "Metrics": [{"Name": name, "Unit": unit}],
            }],
        },
        name: value,
    }))
