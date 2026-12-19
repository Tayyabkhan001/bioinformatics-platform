"""Download a FASTQ file from S3, run FastQC on it, and upload the report."""
import gzip
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

EXIT_INVALID_INPUT = 65


def looks_like_fastq(path):
    """Check the first record: '@name', sequence, '+', and qualities of the same length."""
    opener = gzip.open if path.name.endswith(".gz") else open
    try:
        with opener(path, "rt", encoding="ascii") as handle:
            lines = [handle.readline().rstrip("\r\n") for _ in range(4)]
    except (OSError, EOFError, UnicodeDecodeError):
        return False
    return (
        lines[0].startswith("@") and lines[2].startswith("+")
        and len(lines[1]) > 0 and len(lines[1]) == len(lines[3])
    )


def summarise(archive_path):
    """Read the pass/warn/fail modules and basic statistics from the FastQC zip."""
    with zipfile.ZipFile(archive_path) as archive:
        folder = archive.namelist()[0].split("/")[0]
        modules = archive.read(f"{folder}/summary.txt").decode()
        data = archive.read(f"{folder}/fastqc_data.txt").decode()
    statistics, inside = {}, False
    for line in data.splitlines():
        if line.startswith(">>Basic Statistics"):
            inside = True
        elif line.startswith(">>END_MODULE") and inside:
            break
        elif inside and not line.startswith("#"):
            key, _, value = line.partition("\t")
            statistics[key] = value
    return {
        "tool": "FastQC 0.12.1",
        "statistics": {k: v for k, v in statistics.items() if k != "Filename"},
        "modules": [
            {"status": line.split("\t")[0], "name": line.split("\t")[1]}
            for line in modules.splitlines() if line.count("\t") >= 1
        ],
    }


def main():
    import boto3

    job_id, key = os.environ["JOB_ID"], os.environ["INPUT_KEY"]
    s3 = boto3.client("s3")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        source = work / ("reads.fastq.gz" if key.endswith(".gz") else "reads.fastq")
        s3.download_file(os.environ["UPLOADS_BUCKET"], key, str(source))
        if not looks_like_fastq(source):
            print("The input is not valid FASTQ")
            sys.exit(EXIT_INVALID_INPUT)

        output = work / "output"
        output.mkdir()
        subprocess.run(["fastqc", "--outdir", str(output), str(source)], check=True)

        (output / "reads_fastqc.html").rename(output / "fastqc_report.html")
        (output / "reads_fastqc.zip").rename(output / "fastqc_data.zip")
        (output / "summary.json").write_text(json.dumps(summarise(output / "fastqc_data.zip")))
        content_types = {".html": "text/html", ".zip": "application/zip", ".json": "application/json"}
        for path in sorted(output.iterdir()):
            s3.upload_file(
                str(path), os.environ["RESULTS_BUCKET"], f"results/{job_id}/{path.name}",
                ExtraArgs={"ContentType": content_types[path.suffix]},
            )
    print(f"Finished {job_id}")


if __name__ == "__main__":
    main()
