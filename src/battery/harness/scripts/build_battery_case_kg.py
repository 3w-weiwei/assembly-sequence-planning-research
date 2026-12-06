from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from harness.src.case_study.battery_kg_builder import (
    build_component_alignment_triples,
    build_process_triples,
    parse_work_instruction_html,
    write_jsonl,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build traceable lithium-battery process and cross-source alignment triples."
    )
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--step-model", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    html = args.html.resolve()
    step_model = args.step_model.resolve()
    source_root = args.source_root.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    steps = parse_work_instruction_html(html)
    process_triples = build_process_triples(steps, html)
    alignment_triples = build_component_alignment_triples(step_model, html)
    records = process_triples + alignment_triples
    count = write_jsonl(records, output / "triples.jsonl")

    summary = {
        "process_step_count": len(steps),
        "asp_assembly_step_count": sum(
            item["tail_properties"].get("asp_scope") == "assembly"
            for item in process_triples
            if item["relation"] == "HAS_STEP"
        ),
        "aligned_component_instance_count": len({item["tail"] for item in alignment_triples}),
        "alignment_relation_count": len(alignment_triples),
        "triple_count": count,
        "relation_counts": dict(Counter(item["relation"] for item in records)),
    }
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    files = sorted(path for path in source_root.rglob("*") if path.is_file())
    manifest = {
        "source_root": str(source_root),
        "files": [
            {
                "relative_path": path.relative_to(source_root).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
            for path in files
        ],
        "derived_inputs": [
            {
                "path": str(step_model),
                "size_bytes": step_model.stat().st_size,
                "sha256": sha256(step_model),
            }
        ],
    }
    (output / "source_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
