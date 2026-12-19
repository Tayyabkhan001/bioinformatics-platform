import gzip
import zipfile

import run_blast
import run_fastp
import run_fastqc
import run_phylo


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


def test_fastp_summary():
    stage = {"total_reads": 10, "total_bases": 1000, "q20_rate": 0.9, "q30_rate": 0.8, "gc_content": 0.44}
    summary = run_fastp.summarise({
        "summary": {"before_filtering": stage, "after_filtering": {**stage, "total_reads": 8}},
        "filtering_result": {"low_quality_reads": 2, "too_short_reads": 0, "too_many_N_reads": 0},
        "read1_before_filtering": {"quality_curves": {"mean": [35.04] * 301}},
    })
    assert summary["after"]["reads"] == 8 and summary["before"]["q30"] == 80.0
    assert len(summary["qualityBefore"]) <= 150 and summary["qualityBefore"][0] == [1, 35.0]
    assert summary["qualityAfter"] == []


def test_tree_input_check(tmp_path):
    path = tmp_path / "input.fasta"
    cases = {">a x\nAC-GT\n>b\nacgt\n>c\nACGN\n": True, ">a\nACGT\n>b\nACGT\n": False,
             ">a\nMKVLQE\n>b\nACGT\n>c\nACGT\n": False, "ACGT\n": False, ">a\n>b\nAC\n>c\nAC\n": False, "": False}
    for text, usable in cases.items():
        path.write_text(text)
        assert (run_phylo.read_sequences(path) is not None) == usable, text
    path.write_text(">a x\nAC-GT\n>b\nacgt\n>c\nACGN\n")
    assert run_phylo.read_sequences(path)[0] == ("a x", "ACGT")


def test_tree_is_rooted_at_its_midpoint():
    labels = {"s1": "A (1)", "s2": "B", "s3": "C", "s4": "D's"}
    graph = run_phylo.parse_newick("(s1:1.0,s2:1.0,(s3:2.0,s4:6.0)0.95:1.0);\n")
    tree = run_phylo.midpoint_root(graph, labels)
    # The most distant pair is A or B to D: 1 + 1 + 6 = 8, so the root sits 4 away from D.
    single, rest = tree["children"]
    assert single == {"length": 4.0, "name": "D's"}
    assert rest["length"] == 2.0 and rest["children"][0] == {"length": 2.0, "name": "C"}
    assert rest["children"][1]["support"] == 0.95
    assert run_phylo.count_leaves(tree) == 4
    assert "'D''s':4.0" in run_phylo.to_newick(tree) and "'A (1)':1.0" in run_phylo.to_newick(tree)
