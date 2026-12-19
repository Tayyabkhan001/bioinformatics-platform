"""Unit tests for the pure helper functions of the upload/jobs Lambda handler."""
import importlib.util
import os
import pathlib

os.environ.setdefault("AWS_DEFAULT_REGION", "me-south-1")

HANDLER = pathlib.Path(__file__).resolve().parents[1] / "lambda" / "file-upload-handler.py"
spec = importlib.util.spec_from_file_location("upload_handler", HANDLER)
handler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(handler)


def test_format_timestamp_converts_iso_utc():
    assert handler.format_timestamp("2025-12-08T10:15:30Z") == "2025-12-08 10:15:30 UTC"


def test_format_timestamp_keeps_empty_values():
    assert handler.format_timestamp("") == ""
    assert handler.format_timestamp(None) is None


def test_blast_files_are_mapped_by_name():
    files = ["job1/blast_results.txt", "job1/blast_report.txt", "job1/query.fasta"]
    mapped = handler.map_files_to_analysis_type(files, "blast", "job1")
    assert mapped["results"] == "job1/blast_results.txt"
    assert mapped["report"] == "job1/blast_report.txt"
    assert mapped["fasta"] == "job1/query.fasta"


def test_fastqc_files_are_mapped_by_extension():
    files = ["job2/sample_fastqc.html", "job2/sample_fastqc.zip"]
    mapped = handler.map_files_to_analysis_type(files, "fastqc", "job2")
    assert mapped == {"html": "job2/sample_fastqc.html", "zip": "job2/sample_fastqc.zip"}


def test_fallback_paths_when_no_results_exist_yet():
    assert handler.map_files_to_analysis_type([], "fastqc", "job3") == {
        "html": "job3/input_fastqc.html",
        "zip": "job3/input_fastqc.zip",
    }
    assert handler.map_files_to_analysis_type([], "blast", "job4")["results"] == "job4/blast_results.txt"
