"""Trim a FASTQ file with fastp and compare read quality before and after.

In AWS Batch it reads from and writes to S3. With a file name as argument it prints the summary instead.
"""
import gzip
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_INVALID_INPUT = 65
MAX_POINTS = 150
# fastp cannot detect adapters by itself in small files, so it gets the common Illumina ones.
# It only counts trimmed reads when the main one is given by itself.
MAIN_ADAPTER = "AGATCGGAAGAGCACACGTCTGAACTCCAGTCA"
OTHER_ADAPTERS = Path(__file__).with_name("adapters.fasta")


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


def trim(source, output):
    subprocess.run(
        ["fastp", "--in1", str(source), "--out1", str(output / "trimmed_reads.fastq.gz"),
         "--json", str(output / "fastp.json"), "--html", str(output / "fastp_report.html"),
         "--adapter_sequence", MAIN_ADAPTER, "--adapter_fasta", str(OTHER_ADAPTERS), "--cut_tail", "--cut_mean_quality", "20", "--length_required", "30", "--thread", "1"],
        check=True, stdout=subprocess.DEVNULL,
    )
    # The report loads its chart library from the web. Browsers block that on a secure page unless it is HTTPS.
    report = output / "fastp_report.html"
    report.write_text(report.read_text().replace(
        "http://opengene.org/plotly-1.2.0.min.js", "https://cdn.plot.ly/plotly-1.2.0.min.js"))
    raw = output / "fastp.json"
    summary = summarise(json.loads(raw.read_text()))
    raw.unlink()
    return summary


def summarise(report):
    def numbers(stage):
        values = report["summary"][f"{stage}_filtering"]
        return {
            "reads": values["total_reads"],
            "bases": values["total_bases"],
            "meanLength": values.get("read1_mean_length", 0),
            "q20": round(values["q20_rate"] * 100, 1),
            "q30": round(values["q30_rate"] * 100, 1),
            "gc": round(values["gc_content"] * 100, 1),
        }

    def curve(stage):
        means = report.get(f"read1_{stage}_filtering", {}).get("quality_curves", {}).get("mean", [])
        step = max(1, -(-len(means) // MAX_POINTS))
        return [[i + 1, round(means[i], 1)] for i in range(0, len(means), step)]

    filtered = report["filtering_result"]
    return {
        "tool": "fastp",
        "before": numbers("before"),
        "after": numbers("after"),
        "filtered": {
            "lowQuality": filtered["low_quality_reads"],
            "tooShort": filtered["too_short_reads"],
            "tooManyN": filtered["too_many_N_reads"],
        },
        "adapterTrimmedReads": report.get("adapter_cutting", {}).get("adapter_trimmed_reads", 0),
        "qualityBefore": curve("before"),
        "qualityAfter": curve("after"),
    }


def run_job():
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
        (output / "summary.json").write_text(json.dumps(trim(source, output)))
        content_types = {".html": "text/html", ".gz": "application/gzip", ".json": "application/json"}
        for path in sorted(output.iterdir()):
            s3.upload_file(
                str(path), os.environ["RESULTS_BUCKET"], f"results/{job_id}/{path.name}",
                ExtraArgs={"ContentType": content_types[path.suffix]},
            )
    print(f"Finished {job_id}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        with tempfile.TemporaryDirectory() as folder:
            print(json.dumps(trim(Path(sys.argv[1]), Path(folder))))
    else:
        run_job()
