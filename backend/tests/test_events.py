import io
import json

import dispatcher
import status_updater

JOB_ID = "b" * 32
KEY = f"uploads/{JOB_ID}/input.fasta"


class FakeBatch:
    def __init__(self, fail=False):
        self.jobs, self.fail = [], fail

    def submit_job(self, **kwargs):
        if self.fail:
            raise RuntimeError("no capacity")
        self.jobs.append(kwargs)
        return {"jobId": "batch-1"}


class FakeS3:
    def list_objects_v2(self, Bucket, Prefix):
        return {"Contents": [{"Key": Prefix + "summary.json", "Size": 9}, {"Key": Prefix + "blast_hits.tsv", "Size": 5}]}

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(b'{"totalHits": 1}')}


def upload_event(key=KEY):
    return {"Records": [{"s3": {"object": {"key": key}}}]}


def batch_event(status, **detail):
    return {"detail": {"jobName": f"blast-{JOB_ID}", "status": status, **detail}}


def saved_values(table):
    return table.updates[-1]["ExpressionAttributeValues"]


def test_upload_starts_one_batch_job(table, monkeypatch):
    batch = FakeBatch()
    monkeypatch.setattr(dispatcher.boto3, "client", lambda *args, **kwargs: batch)
    table.items[JOB_ID] = {"jobId": JOB_ID, "analysisType": "blast"}
    dispatcher.handler(upload_event(), None)
    assert batch.jobs[0]["jobDefinition"] == "blast-def"
    assert batch.jobs[0]["jobName"] == f"blast-{JOB_ID}"
    assert "command" not in batch.jobs[0]["containerOverrides"]


def test_repeated_or_unexpected_uploads_start_nothing(table, monkeypatch):
    batch = FakeBatch()
    monkeypatch.setattr(dispatcher.boto3, "client", lambda *args, **kwargs: batch)
    dispatcher.handler(upload_event("uploads/other.txt"), None)
    table.refuse = True
    dispatcher.handler(upload_event(), None)
    assert batch.jobs == []


def test_failed_submission_marks_the_job_failed(table, monkeypatch):
    monkeypatch.setattr(dispatcher.boto3, "client", lambda *args, **kwargs: FakeBatch(fail=True))
    table.items[JOB_ID] = {"jobId": JOB_ID, "analysisType": "blast"}
    dispatcher.handler(upload_event(), None)
    assert saved_values(table)[":failed"] == "FAILED"


def test_success_saves_files_and_summary(table, monkeypatch, capsys):
    monkeypatch.setattr(status_updater.boto3, "client", lambda *args, **kwargs: FakeS3())
    status_updater.handler(batch_event("SUCCEEDED", startedAt=1000, stoppedAt=6000), None)
    values = saved_values(table)
    assert values[":status"] == "COMPLETED"
    assert values[":files"] == [{"name": "blast_hits.tsv", "size": 5}]
    assert json.loads(values[":summaryJson"]) == {"totalHits": 1}
    assert '"JobDuration": 5.0' in capsys.readouterr().out


def test_failures_are_explained(table):
    status_updater.handler(batch_event("FAILED", container={"exitCode": 65}), None)
    assert "not valid nucleotide FASTA" in saved_values(table)[":errorMessage"]
    status_updater.handler(batch_event("FAILED", container={"exitCode": 65}, jobName=f"phylo-{JOB_ID}"), None)
    assert "3 to 50 sequences" in saved_values(table)[":errorMessage"]
    status_updater.handler(batch_event("FAILED", statusReason="Job attempt duration exceeded timeout"), None)
    assert "too long" in saved_values(table)[":errorMessage"]


def test_late_events_do_not_overwrite_a_finished_job(table, capsys):
    table.refuse = True
    status_updater.handler(batch_event("FAILED"), None)
    assert "JobsFailed" not in capsys.readouterr().out


def test_other_batch_jobs_are_ignored(table):
    status_updater.handler({"detail": {"jobName": "something-else", "status": "FAILED"}}, None)
    assert table.updates == []
