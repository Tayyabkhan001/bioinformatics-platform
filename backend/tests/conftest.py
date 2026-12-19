import os
import pathlib
import sys

import pytest
from botocore.exceptions import ClientError

ROOT = pathlib.Path(__file__).resolve().parents[2]
for folder in ("backend/lambda", "containers/blast", "containers/fastqc", "containers/fastp", "containers/phylo"):
    sys.path.insert(0, str(ROOT / folder))

os.environ.update({
    "AWS_REGION": "ap-southeast-2",
    "AWS_DEFAULT_REGION": "ap-southeast-2",
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "JOBS_TABLE": "jobs",
    "UPLOADS_BUCKET": "uploads-bucket",
    "RESULTS_BUCKET": "results-bucket",
    "MAX_UPLOAD_BYTES": "10000000",
    "MAX_NCBI_BYTES": "2000000",
    "DAILY_JOB_LIMIT": "100",
    "RETENTION_DAYS": "7",
    "JOB_QUEUE": "queue",
    "FASTQC_JOB_DEFINITION": "fastqc-def",
    "BLAST_JOB_DEFINITION": "blast-def",
    "FASTP_JOB_DEFINITION": "fastp-def",
    "PHYLO_JOB_DEFINITION": "phylo-def",
})


class FakeTable:
    """Records calls. Set `refuse` to act like a failed DynamoDB condition."""

    def __init__(self):
        self.items, self.updates, self.refuse = {}, [], False

    def put_item(self, Item):
        self.items[Item["jobId"]] = Item

    def get_item(self, Key):
        item = self.items.get(Key["jobId"])
        return {"Item": item} if item else {}

    def update_item(self, **kwargs):
        if self.refuse:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
        self.updates.append(kwargs)
        return {"Attributes": self.items.get(kwargs["Key"]["jobId"], {})}


@pytest.fixture
def table(monkeypatch):
    import api
    import dispatcher
    import status_updater

    fake = FakeTable()
    for module in (api, dispatcher, status_updater):
        monkeypatch.setattr(module, "jobs_table", lambda: fake)
    return fake
