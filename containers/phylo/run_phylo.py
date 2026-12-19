"""Align sequences with MAFFT, build a tree with FastTree, and root it at its midpoint.

In AWS Batch it reads from and writes to S3. With a file name as argument it prints the summary instead.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_INVALID_INPUT = 65
MIN_SEQUENCES, MAX_SEQUENCES = 3, 50
MAX_LENGTH, MAX_TOTAL = 35_000, 300_000
NUCLEOTIDES = re.compile(r"^[ACGTUNRYSWKMBDHV-]+$", re.IGNORECASE)
TOKENS = re.compile(r"[(),;]|:[^(),;]+|[^(),:;]+")


def read_sequences(path):
    """Return [(label, sequence)], or None if the file cannot be used for a tree."""
    records = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith(">"):
                records.append([line[1:].strip()[:60] or f"Sequence {len(records) + 1}", []])
            elif line and not records:
                return None
            elif line:
                records[-1][1].append(line)
    except UnicodeDecodeError:
        return None
    # Gaps are removed because MAFFT aligns the sequences again.
    sequences = [(label, "".join(parts).replace("-", "")) for label, parts in records]
    usable = (
        MIN_SEQUENCES <= len(sequences) <= MAX_SEQUENCES
        and all(0 < len(s) <= MAX_LENGTH and NUCLEOTIDES.match(s) for _, s in sequences)
        and sum(len(s) for _, s in sequences) <= MAX_TOTAL
    )
    return sequences if usable else None


def parse_newick(text):
    """Turn Newick text into edges: {node: {neighbour: (length, support)}}. Leaves keep their names."""
    graph, stack, last, counter = {}, [], None, 0

    def connect(parent, child):
        graph.setdefault(parent, {})[child] = graph.setdefault(child, {})[parent] = (0.0, None)

    def change(length=None, support=None):
        parent = stack[-1]
        old = graph[last][parent]
        new = (old[0] if length is None else length, old[1] if support is None else support)
        graph[last][parent] = graph[parent][last] = new

    closed = False
    for token in TOKENS.findall(text.strip()):
        if token == "(":
            counter += 1
            node = counter
            graph.setdefault(node, {})
            if stack:
                connect(stack[-1], node)
            stack.append(node)
            closed = False
        elif token == ")":
            last, closed = stack.pop(), True
        elif token == ",":
            closed = False
        elif token == ";":
            break
        elif token.startswith(":"):
            if stack:
                change(length=max(0.0, float(token[1:])))
        elif closed:
            if stack:
                change(support=float(token))
        else:
            last = token
            connect(stack[-1], last)
    return graph


def midpoint_root(graph, labels):
    """Place the root halfway between the two most distant sequences, and return nested dictionaries."""
    def distances(start):
        found, queue = {start: (0.0, None)}, [start]
        for node in queue:
            for neighbour, (length, _) in graph[node].items():
                if neighbour not in found:
                    found[neighbour] = (found[node][0] + length, node)
                    queue.append(neighbour)
        return found

    def farthest(found):
        return max((n for n in found if n in labels), key=lambda n: found[n][0])

    first = farthest(distances(next(iter(labels))))
    found = distances(first)
    node = farthest(found)
    half = found[node][0] / 2
    while found[node][1] != first and found[found[node][1]][0] > half:
        node = found[node][1]
    parent = found[node][1]
    _, support = graph[node][parent]
    below = found[node][0] - half

    def build(current, previous, length, support):
        result = {"length": round(length, 6)}
        if current in labels:
            result["name"] = labels[current]
            return result
        if support is not None:
            result["support"] = round(support, 2)
        result["children"] = [
            build(n, current, *edge) for n, edge in graph[current].items() if n != previous
        ]
        result["children"].sort(key=count_leaves)
        return result

    sides = [build(node, parent, below, support), build(parent, node, half - found[parent][0], support)]
    return {"length": 0, "children": sorted(sides, key=count_leaves)}


def count_leaves(node):
    return 1 if "name" in node else sum(count_leaves(child) for child in node["children"])


def to_newick(node):
    if "name" in node:
        return "'" + node["name"].replace("'", "''") + f"':{node['length']}"
    inner = ",".join(to_newick(child) for child in node["children"])
    return f"({inner}){node.get('support', '')}:{node['length']}"


def build_tree(sequences, output):
    # Short safe names for the tools. The real names return afterwards.
    labels = {f"s{i}": label for i, (label, _) in enumerate(sequences, 1)}
    source = output.parent / "renamed.fasta"
    source.write_text("".join(f">s{i}\n{s}\n" for i, (_, s) in enumerate(sequences, 1)))
    aligned = subprocess.run(
        ["mafft", "--auto", "--quiet", "--thread", "1", str(source)],
        check=True, stdout=subprocess.PIPE, text=True,
    ).stdout
    newick = subprocess.run(
        ["fasttree", "-nt", "-gtr", "-quiet", "-nopr"],
        check=True, stdout=subprocess.PIPE, input=aligned, text=True,
    ).stdout
    tree = midpoint_root(parse_newick(newick), labels)
    named = re.sub(r"^>(s\d+)$", lambda m: ">" + labels[m.group(1)], aligned, flags=re.MULTILINE)
    (output / "alignment.fasta").write_text(named, encoding="utf-8")
    (output / "tree.nwk").write_text(to_newick(tree).rsplit(":", 1)[0] + ";\n", encoding="utf-8")
    first = "".join(aligned.split(">")[1].split("\n")[1:])
    return {"tool": "MAFFT and FastTree", "sequences": len(sequences), "alignmentLength": len(first), "tree": tree}


def run_job():
    import boto3

    job_id = os.environ["JOB_ID"]
    s3 = boto3.client("s3")
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / "input.fasta"
        s3.download_file(os.environ["UPLOADS_BUCKET"], os.environ["INPUT_KEY"], str(source))
        sequences = read_sequences(source)
        if sequences is None:
            print("The input cannot be used for a tree")
            sys.exit(EXIT_INVALID_INPUT)
        output = Path(temp) / "output"
        output.mkdir()
        (output / "summary.json").write_text(json.dumps(build_tree(sequences, output)))
        for path in sorted(output.iterdir()):
            content_type = "application/json" if path.suffix == ".json" else "text/plain; charset=utf-8"
            s3.upload_file(
                str(path), os.environ["RESULTS_BUCKET"], f"results/{job_id}/{path.name}",
                ExtraArgs={"ContentType": content_type},
            )
    print(f"Finished {job_id}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        with tempfile.TemporaryDirectory() as folder:
            results = Path(folder) / "output"
            results.mkdir()
            print(json.dumps(build_tree(read_sequences(Path(sys.argv[1])), results)))
    else:
        run_job()
