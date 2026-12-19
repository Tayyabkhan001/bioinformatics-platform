import json

import api
import ncbi

JOB_ID = "a" * 32


def call(route, body=None, **path):
    event = {"routeKey": route, "body": json.dumps(body) if body is not None else None, "pathParameters": path}
    response = api.handler(event, None)
    return response["statusCode"], json.loads(response["body"])


def test_upload_job_returns_a_size_limited_regional_upload_form(table):
    status, body = call("POST /jobs", {"fileName": "reads.fastq", "analysisType": "fastqc"})
    assert status == 201
    assert body["status"] == "AWAITING_UPLOAD"
    assert "ap-southeast-2" in body["upload"]["url"]
    assert body["upload"]["fields"]["key"] == f"uploads/{body['jobId']}/input.fastq"
    assert "s3Key" not in body


def test_dangerous_file_names_never_reach_the_storage_key(table):
    status, body = call("POST /jobs", {"fileName": "../$(rm -rf x);a.fasta", "analysisType": "blast"})
    assert status == 201
    assert body["upload"]["fields"]["key"] == f"uploads/{body['jobId']}/input.fasta"
    assert "$" not in body["fileName"] and "/" not in body["fileName"]


def test_wrong_file_types_and_bad_json_are_rejected(table):
    assert call("POST /jobs", {"fileName": "reads.fastq", "analysisType": "blast"})[0] == 400
    assert call("POST /jobs", {"fileName": "a.txt", "analysisType": "other"})[0] == 400
    assert call("POST /jobs", ["not", "an", "object"])[0] == 400
    assert api.handler({"routeKey": "POST /jobs", "body": "{oops"}, None)["statusCode"] == 400


def test_daily_limit_returns_429(table):
    table.refuse = True
    assert call("POST /jobs", {"fileName": "a.fasta", "analysisType": "blast"})[0] == 429


def test_unknown_and_malformed_job_ids_return_404(table):
    assert call("GET /jobs/{jobId}", jobId=JOB_ID)[0] == 404
    assert call("GET /jobs/{jobId}", jobId="quota#2026-12-20")[0] == 404


def test_only_recorded_files_of_finished_jobs_can_be_downloaded(table):
    table.items[JOB_ID] = {"jobId": JOB_ID, "status": "COMPLETED", "files": [{"name": "blast_hits.tsv", "size": 5}]}
    route = "GET /jobs/{jobId}/files/{name}"
    status, body = call(route, jobId=JOB_ID, name="blast_hits.tsv")
    assert status == 200 and f"results/{JOB_ID}/blast_hits.tsv" in body["downloadUrl"]
    assert call(route, jobId=JOB_ID, name="../secret")[0] == 404
    table.items[JOB_ID]["status"] = "RUNNING"
    assert call(route, jobId=JOB_ID, name="blast_hits.tsv")[0] == 404


def test_ncbi_job_saves_the_real_sequence(table, monkeypatch):
    saved = {}

    class FakeS3:
        def put_object(self, **kwargs):
            saved.update(kwargs)

    monkeypatch.setattr(api, "s3_client", FakeS3)
    monkeypatch.setattr(ncbi, "fetch_fasta", lambda accession, limit: b">NM_000518.5 HBB\nACGT\n")
    status, body = call("POST /jobs/ncbi", {"accessionId": " nm_000518.5 "})
    assert status == 201
    assert body["accessionId"] == "NM_000518.5"
    assert saved["Body"].startswith(b">NM_000518.5")
    assert saved["Key"] == f"uploads/{body['jobId']}/input.fasta"


def test_internal_errors_are_not_shown_to_visitors(table, monkeypatch):
    def broken(_event):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(api, "load_job", broken)
    status, body = call("GET /jobs/{jobId}", jobId=JOB_ID)
    assert status == 500 and "secret" not in body["error"]


def test_new_tools_accept_their_file_types(table):
    status, body = call("POST /jobs", {"fileName": "reads.fq.gz", "analysisType": "fastp"})
    assert status == 201 and body["upload"]["fields"]["key"].endswith("/input.fastq.gz")
    status, body = call("POST /jobs", {"fileName": "genes.fa", "analysisType": "phylo"})
    assert status == 201 and body["upload"]["fields"]["key"].endswith("/input.fasta")
    assert call("POST /jobs", {"fileName": "genes.fa", "analysisType": "fastp"})[0] == 400
