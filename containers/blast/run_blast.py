"""Download a FASTA file from S3, search it against the reference set, and upload the results."""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_INVALID_INPUT = 65
DATABASE = "/opt/reference/references"
COLUMNS = ["query", "subject", "identity", "length", "evalue", "bitscore", "coverage", "title"]
NUCLEOTIDES = re.compile(r"^[ACGTUNRYSWKMBDHV*-]+$", re.IGNORECASE)


def count_sequences(path):
    """Return the number of nucleotide records, or 0 if the file is not nucleotide FASTA."""
    count, has_bases = 0, True
    try:
        with open(path, encoding="ascii") as handle:
            for line in (raw.strip() for raw in handle):
                if not line:
                    continue
                if line.startswith(">"):
                    if not has_bases:
                        return 0
                    count, has_bases = count + 1, False
                elif count == 0 or not NUCLEOTIDES.match(line):
                    return 0
                else:
                    has_bases = True
    except UnicodeDecodeError:
        return 0
    return count if has_bases else 0


def parse_hits(table, limit=10):
    hits = []
    for line in table.splitlines():
        values = line.split("\t")
        if len(values) == len(COLUMNS):
            hit = dict(zip(COLUMNS, values))
            for number in ("identity", "bitscore", "coverage"):
                hit[number] = float(hit[number])
            hit["length"] = int(hit["length"])
            hits.append(hit)
    hits.sort(key=lambda hit: hit["bitscore"], reverse=True)
    return hits[:limit], len(hits)


def main():
    import boto3

    job_id = os.environ["JOB_ID"]
    s3 = boto3.client("s3")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        query = work / "query.fasta"
        s3.download_file(os.environ["UPLOADS_BUCKET"], os.environ["INPUT_KEY"], str(query))
        sequences = count_sequences(query)
        if not sequences:
            print("The input is not valid nucleotide FASTA")
            sys.exit(EXIT_INVALID_INPUT)

        output = work / "output"
        output.mkdir()
        archive = work / "results.asn"
        subprocess.run(
            ["blastn", "-task", "blastn", "-query", str(query), "-db", DATABASE, "-evalue", "1e-5",
             "-max_target_seqs", "10", "-max_hsps", "1", "-outfmt", "11", "-out", str(archive)],
            check=True,
        )
        fields = "qseqid sacc pident length evalue bitscore qcovs stitle"
        table = format_results(archive, f"6 {fields}")
        (output / "blast_hits.tsv").write_text("\t".join(COLUMNS) + "\n" + table)
        (output / "blast_report.txt").write_text(format_results(archive, "0"))
        hits, total = parse_hits(table)
        (output / "summary.json").write_text(json.dumps({
            "tool": "BLAST+ 2.15.0 (blastn)",
            "sequences": sequences,
            "totalHits": total,
            "hits": hits,
        }))
        content_types = {".tsv": "text/tab-separated-values", ".txt": "text/plain", ".json": "application/json"}
        for path in sorted(output.iterdir()):
            s3.upload_file(
                str(path), os.environ["RESULTS_BUCKET"], f"results/{job_id}/{path.name}",
                ExtraArgs={"ContentType": content_types[path.suffix]},
            )
    print(f"Finished {job_id}: {total} hits")


def format_results(archive, outfmt):
    return subprocess.run(
        ["blast_formatter", "-archive", str(archive), "-outfmt", outfmt],
        check=True, capture_output=True, text=True,
    ).stdout


if __name__ == "__main__":
    main()
