"""Check that a fresh clone contains the captured evidence and figures."""

import csv
from graphlib import TopologicalSorter
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import posixpath
import re
import struct
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def file_digest(path):
    with path.open("rb") as stream:
        digest = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest()


def check_file(row):
    path = ROOT / row["path"]
    check(path.is_file(), f"Missing file: {row['path']}")
    check(path.stat().st_size == row["bytes"], f"Size mismatch: {row['path']}")
    check(file_digest(path) == row["sha256"], f"Checksum mismatch: {row['path']}")


def artifact(case, alias):
    rows = load_json(ROOT / f"results/{case}/source-inventory.json")
    return ROOT / next(row["path"] for row in rows if row["alias"] == alias)


def verify_graph(case, expected_nodes, expected_edges):
    graph = load_json(ROOT / f"data/processed/{case}/neo4j/graph.json")
    nodes = {node["id"] for node in graph["nodes"]}
    edges = {edge["id"] for edge in graph["edges"]}
    check(len(nodes) == len(graph["nodes"]) == expected_nodes, f"{case}: node count")
    check(len(edges) == len(graph["edges"]) == expected_edges, f"{case}: edge count")
    check(
        all(edge["source"] in nodes and edge["target"] in nodes for edge in graph["edges"]),
        f"{case}: a graph relationship has an unresolved endpoint",
    )
    print(f"{case} Neo4j: {len(nodes)} nodes, {len(edges)} relationships")


def verify_plan(case, alias, parts, steps, edge_count, hard_count):
    plan = load_json(artifact(case, alias))
    dag = plan["constraint_dag"]
    nodes = {node["node_id"] for node in dag["nodes"]}
    check(len(plan["part_analyses"]) == parts, f"{case}: instance count")
    check(nodes == {step["step_id"] for step in plan["sequence_steps"]}, f"{case}: step IDs")
    check(len(nodes) == len(dag["nodes"]) == len(plan["sequence_steps"]) == steps, f"{case}: step count")
    edges = dag["edges"]
    check(len(edges) == edge_count, f"{case}: edge count")
    check(sum(edge["is_hard_constraint"] for edge in edges) == hard_count, f"{case}: hard edges")
    order = TopologicalSorter({node: set() for node in nodes})
    for edge in edges:
        check(edge["target"] in nodes and edge["source"] in nodes, f"{case}: invalid edge endpoint")
        order.add(edge["target"], edge["source"])
    check(len(tuple(order.static_order())) == steps, f"{case}: topological order")
    if case == "battery":
        check(
            [gap["gap_id"] for gap in plan["knowledge_gaps"]] == [f"G{i}" for i in range(1, 8)],
            "battery: expected the seven registered gaps",
        )
    print(f"{case} archived plan: {parts} instances, {steps} steps, {hard_count} hard edges")


def verify_vise_samples():
    report = load_json(artifact("vise", "V05"))
    with artifact("vise", "V06").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    check(len(rows) == 322, "The vise CSV should contain 322 samples")
    for candidate in report["candidates"]:
        subset = [r for r in rows if r["candidate_id"] == candidate["candidate_id"]]
        check(len(subset) == candidate["sample_count"] == 161, "Vise sample count mismatch")
        for row, detail in zip(subset, candidate["samples"], strict=True):
            for key in ("offset_mm", "total_interference_volume_mm3"):
                check(isclose(float(row[key]), detail[key], abs_tol=1e-9), f"Vise sample: {key}")
            check(row["status"] == detail["status"], "Vise sample status mismatch")
        volumes = [float(row["total_interference_volume_mm3"]) for row in subset]
        check(isclose(max(volumes), candidate["max_interference_volume_mm3"]), "Vise peak mismatch")
        threshold = candidate["sampling"]["threshold_mm3"]
        first = next((float(r["offset_mm"]) for r in subset
                      if float(r["total_interference_volume_mm3"]) > threshold), None)
        check(first == candidate["first_interference_offset_mm"], "Vise first interference mismatch")
    print(f"Vise geometry: {len(rows)} archived CSV samples agree with the report")


WORD_NAMESPACES = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
}


def word_figures(manuscript):
    """Resolve each numbered caption to the Word image that precedes it."""
    relationships = ElementTree.fromstring(manuscript.read("word/_rels/document.xml.rels"))
    targets = {
        relation.attrib["Id"]: relation.attrib["Target"]
        for relation in relationships
        if relation.attrib["Type"].endswith("/image")
    }
    document = ElementTree.fromstring(manuscript.read("word/document.xml"))
    embed = "{" + WORD_NAMESPACES["r"] + "}embed"
    text_tags = {"{" + WORD_NAMESPACES[ns] + "}t" for ns in ("w", "m")}
    pictures = {}
    preceding_image = None
    for paragraph in document.findall(".//w:p", WORD_NAMESPACES):
        images = paragraph.findall(".//a:blip", WORD_NAMESPACES)
        if images:
            check(len(images) == 1 and preceding_image is None, "Ambiguous image before caption")
            target = targets[images[0].attrib[embed]]
            preceding_image = (target.lstrip("/") if target.startswith("/") else
                               posixpath.normpath(posixpath.join("word", target)))
        caption = "".join(t.text or "" for t in paragraph.iter() if t.tag in text_tags).strip()
        number = re.match(r"^图\s*(\d+)(?=\s|[.．、:：])", caption)
        if number:
            number = int(number[1])
            check(preceding_image is not None and number not in pictures, f"Ambiguous caption {number}")
            pictures[number] = (preceding_image, caption)
            preceding_image = None
    check(preceding_image is None, "The Word package contains an unassigned image")
    return pictures


def verify_figures():
    figures = load_json(ROOT / "figures/index.json")
    numbers = [row["figure"] for row in figures]
    check(numbers == list(range(1, 12)), "Expected eleven numbered figures")
    with ZipFile(ROOT / "manuscript/current/2026-11-03-annotated.docx") as manuscript:
        matches = word_figures(manuscript)
        check(sorted(matches) == numbers, "Word captions do not match the figure index")
        for row in figures:
            number = row["figure"]
            media, caption = matches[number]
            blob = manuscript.read(media)
            check(row["word_media_path"] == media, f"Figure {number} Word relationship changed")
            check(row["manuscript_caption"] == caption, f"Figure {number} Word caption changed")
            check((ROOT / row["embedded"]).read_bytes() == blob,
                  f"Figure {number} differs from the current manuscript")
            check(sha256(blob).hexdigest() == row["embedded_sha256"], f"Figure {number} SHA-256 mismatch")
            check(list(struct.unpack(">2I", blob[16:24])) == row["embedded_size_px"],
                  f"Figure {number} dimensions changed")
            check(any((ROOT / path).is_file() for path in row["editable_candidates"]),
                  f"Missing source candidate for figure {number}")
    print(f"All {len(figures)} manuscript images match their Word captions and embedded PNGs")


def main():
    manifest = load_json(ROOT / "docs/archive-manifest.json")
    for row in manifest:
        check_file(row)
    print(f"Verified {len(manifest)} archive checksums")
    for case, prefix, expected in (("vise", "V", 49), ("battery", "B", 52)):
        inventory = load_json(ROOT / f"results/{case}/source-inventory.json")
        check(len(inventory) == expected, f"{case}: expected {expected} source snapshots")
        for row in inventory:
            check(row["alias"].startswith(prefix), f"Unexpected alias {row['alias']}")
            check_file(row)
    for case, alias, entry in (
        ("vise", "V25", "build_vise_case_result.py"),
        ("battery", "B19", "build_battery_case_result.py"),
        ("battery", "B20", "run_battery_case.py"),
    ):
        source = ROOT / f"src/{case}/harness/scripts/{entry}"
        check(source.read_text(encoding="utf-8") == artifact(case, alias).read_text(encoding="utf-8"),
              f"Source content mismatch after line-ending normalization: {alias}")
    verify_graph("vise", 2136, 2249)
    verify_graph("battery", 1761, 4701)
    verify_plan("vise", "V01", 15, 13, 13, 13)
    verify_plan("battery", "B01", 19, 6, 5, 5)
    verify_vise_samples()
    verify_figures()


if __name__ == "__main__":
    main()
