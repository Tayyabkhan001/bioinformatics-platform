import gzip
import zipfile

import run_blast
import run_fastqc


def test_fastq_check(tmp_path):
    good = tmp_path / "reads.fastq"
    good.write_text("@r1\nACGT\n+\nIIII\n")
    packed = tmp_path / "reads.fastq.gz"
    packed.write_bytes(gzip.compress(good.read_bytes()))
    bad = tmp_path / "bad.fastq"
    bad.write_text(">r1\nACGT\n")
    fake_gzip = tmp_path / "fake.fastq.gz"
    fake_gzip.write_text("not gzip")
    assert run_fastqc.looks_like_fastq(good) and run_fastqc.looks_like_fastq(packed)
    assert not run_fastqc.looks_like_fastq(bad) and not run_fastqc.looks_like_fastq(fake_gzip)


def test_fastqc_summary(tmp_path):
    path = tmp_path / "data.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("reads_fastqc/summary.txt", "PASS\tBasic Statistics\treads\nWARN\tPer base content\treads\n")
        archive.writestr("reads_fastqc/fastqc_data.txt",
                         ">>Basic Statistics\tpass\n#Measure\tValue\nFilename\treads\n%GC\t45\n>>END_MODULE\n")
    summary = run_fastqc.summarise(path)
    assert summary["statistics"] == {"%GC": "45"}
    assert summary["modules"][1] == {"status": "WARN", "name": "Per base content"}


def test_fasta_check(tmp_path):
    path = tmp_path / "query.fasta"
    cases = {">a\nACGTN\n>b\nacgt\n": 2, "ACGT\n": 0, ">a\nMKVLQE\n": 0, ">a\n": 0, ">a\n>b\nACGT\n": 0, "": 0}
    for text, expected in cases.items():
        path.write_text(text)
        assert run_blast.count_sequences(path) == expected, text


def test_hits_are_sorted_by_score():
    table = "q\tA\t90.0\t100\t1e-20\t150\t80\tFirst\nq\tB\t99.0\t100\t0.0\t300\t100\tSecond\n"
    hits, total = run_blast.parse_hits(table)
    assert total == 2 and hits[0]["title"] == "Second" and hits[0]["identity"] == 99.0
