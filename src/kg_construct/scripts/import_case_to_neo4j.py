#!/usr/bin/env python3
r"""Import generated KG JSONL artifacts into Neo4j.

Default mode reads already generated `triples.jsonl` files and imports them into
Neo4j. This is the recommended case-study import path because it does not rerun
PDF/image/STEP parsing or LLM/VLM extraction.

Use `--rebuild` only when you intentionally want to rebuild local artifacts from
raw case files before importing.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

# Allow running this script directly from the repository root.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from kg_construct.config import (
    ExtractionConfig,
    ImageConfig,
    LLMConfig,
    Neo4jConfig,
    PDFConfig,
    PipelineConfig,
    STEPConfig,
)
from kg_construct.models import OpenKnowledgeRelation, PipelineArtifact, SourceRef, TraceableTriple
from kg_construct.ontology import default_ontology

logger = logging.getLogger("kg_construct.neo4j_import")


def setup_logging(debug: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def package_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_case_root() -> Path:
    return package_root() / "case_study" / "raw" / "锂电池"


def default_artifacts_dir() -> Path:
    return package_root() / "case_study" / "output" / "kg"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Import manuscript-aligned generated KG artifacts into Neo4j.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument(
        "inputs",
        nargs="*",
        help="Generated triples.jsonl files or artifact directories. In --rebuild mode these are raw source files.",
    )
    p.add_argument("--artifacts-dir", default=str(default_artifacts_dir()), help="Directory containing generated artifact subfolders")
    p.add_argument("--dry-run", action="store_true", help="Print selected triples.jsonl files and exit")
    p.add_argument("--validate", action="store_true", help="Re-run ontology validation on loaded triples before importing")

    rebuild = p.add_argument_group("optional rebuild mode")
    rebuild.add_argument("--rebuild", action="store_true", help="Rebuild artifacts from raw source files before importing")
    rebuild.add_argument("--case-root", default=str(default_case_root()), help="Raw case-study root directory for --rebuild")
    rebuild.add_argument("--output", default=str(default_artifacts_dir()), help="Local artifact output directory for --rebuild")
    rebuild.add_argument("--step-only", action="store_true", help="In --rebuild mode, only process STEP files")
    rebuild.add_argument("--all-step", action="store_true", help="In --rebuild --step-only mode, process all STEP files")
    rebuild.add_argument("--assembly-step", default="总装.STEP", help="Default assembly STEP file for --rebuild --step-only")
    rebuild.add_argument("--full-case", action="store_true", help="In --rebuild mode, discover PDF, root images, and default assembly STEP")

    neo4j = p.add_argument_group("Neo4j")
    neo4j.add_argument("--neo4j-uri", default=os.environ.get("KG_NEO4J_URI", "bolt://localhost:7687"))
    neo4j.add_argument("--neo4j-user", default=os.environ.get("KG_NEO4J_USERNAME", "neo4j"))
    neo4j.add_argument("--neo4j-password", default=os.environ.get("KG_NEO4J_PASSWORD", ""))
    neo4j.add_argument("--neo4j-database", default=os.environ.get("KG_NEO4J_DATABASE", "test"))

    llm = p.add_argument_group("OpenAI-compatible LLM/VLM for --rebuild only")
    llm.add_argument("--api-key", default=os.environ.get("KG_LLM_API_KEY", ""))
    llm.add_argument("--base-url", default=os.environ.get("KG_LLM_BASE_URL", ""))
    llm.add_argument("--model", default=os.environ.get("KG_LLM_MODEL", "qwen3.6-flash"))

    stage = p.add_argument_group("stage switches for --rebuild only")
    stage.add_argument("--no-pdf", action="store_true", help="Disable PDF processing in --rebuild mode")
    stage.add_argument("--no-image", action="store_true", help="Disable image processing in --rebuild mode")
    stage.add_argument("--no-step", action="store_true", help="Disable STEP processing in --rebuild mode")
    stage.add_argument("--no-llm", action="store_true", help="Disable text LLM extraction in --rebuild mode")

    p.add_argument("--debug", action="store_true", help="Verbose logging")
    return p


# ---------------------------------------------------------------------------
# Generated artifact import mode
# ---------------------------------------------------------------------------


def discover_triples(inputs: List[str], artifacts_dir: Path) -> List[Path]:
    if inputs:
        selected: List[Path] = []
        for raw in inputs:
            path = Path(raw).resolve()
            if path.is_file() and path.name == "triples.jsonl":
                selected.append(path)
            elif path.is_dir():
                triples = path / "triples.jsonl"
                if triples.exists():
                    selected.append(triples)
                else:
                    selected.extend(sorted(path.rglob("triples.jsonl")))
            else:
                raise SystemExit(f"Input is not a triples.jsonl file or artifact directory: {path}")
        return sorted({p.resolve(): p for p in selected}.values())

    if not artifacts_dir.exists():
        raise SystemExit(f"Artifacts directory does not exist: {artifacts_dir}")
    return sorted({p.resolve(): p for p in artifacts_dir.rglob("triples.jsonl")}.values())


def load_artifact_from_triples(triples_path: Path, validate: bool = False) -> PipelineArtifact:
    artifact = PipelineArtifact(source_file=str(triples_path.parent))
    triples: List[TraceableTriple] = []
    with triples_path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {triples_path}:{line_no}: {exc}") from exc
            triples.append(triple_from_dict(item))

    artifact.triples = triples
    open_knowledge_path = triples_path.parent / "open_knowledge.jsonl"
    if open_knowledge_path.exists():
        artifact.open_knowledge = load_open_knowledge(open_knowledge_path)
    report_path = triples_path.parent / "validation_report.json"
    if report_path.exists():
        try:
            artifact.validation_report = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            artifact.validation_report = {}

    if validate:
        validation = default_ontology.validate_and_merge(artifact.triples)
        open_validation = default_ontology.validate_open_knowledge(artifact.open_knowledge)
        artifact.triples = validation.accepted
        artifact.open_knowledge = open_validation.accepted
        artifact.validation_report = {
            "fixed_triples": {
                "accepted": len(validation.accepted),
                "rejected": len(validation.rejected),
                "merged_count": validation.merged_count,
                "generated_count": validation.generated_count,
                "issues": [issue.__dict__ for issue in validation.rejected[:50]],
            },
            "open_knowledge": {
                "accepted": len(open_validation.accepted),
                "rejected": len(open_validation.rejected),
                "merged_count": open_validation.merged_count,
                "issues": [issue.__dict__ for issue in open_validation.rejected[:50]],
            },
        }
    elif not artifact.validation_report:
        artifact.validation_report = {
            "fixed_triples": {"accepted": len(artifact.triples), "rejected": 0},
            "open_knowledge": {"accepted": len(artifact.open_knowledge), "rejected": 0},
            "loaded_from": str(triples_path),
        }

    return artifact


def triple_from_dict(item: Dict[str, Any]) -> TraceableTriple:
    sigma_raw = item.get("sigma") or {}
    sigma = SourceRef(
        source_type=str(sigma_raw.get("source_type", "")),
        source_id=str(sigma_raw.get("source_id", "")),
        locator=str(sigma_raw.get("locator", "")),
        text_excerpt=str(sigma_raw.get("text_excerpt", "")),
        metadata=sigma_raw.get("metadata") if isinstance(sigma_raw.get("metadata"), dict) else {},
    )
    return TraceableTriple(
        head=str(item.get("head", "")),
        relation=str(item.get("relation", "")),
        tail=str(item.get("tail", "")),
        sigma=sigma,
        head_label=str(item.get("head_label", "")),
        tail_label=str(item.get("tail_label", "")),
        confidence=float(item.get("confidence", 1.0) or 1.0),
        properties=item.get("properties") if isinstance(item.get("properties"), dict) else {},
        head_properties=item.get("head_properties") if isinstance(item.get("head_properties"), dict) else {},
        tail_properties=item.get("tail_properties") if isinstance(item.get("tail_properties"), dict) else {},
    )


def load_open_knowledge(path: Path) -> List[OpenKnowledgeRelation]:
    relations: List[OpenKnowledgeRelation] = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {path}:{line_no}: {exc}") from exc
            relations.append(open_relation_from_dict(item))
    return relations


def open_relation_from_dict(item: Dict[str, Any]) -> OpenKnowledgeRelation:
    sigma_raw = item.get("sigma") or {}
    sigma = SourceRef(
        source_type=str(sigma_raw.get("source_type", "")),
        source_id=str(sigma_raw.get("source_id", "")),
        locator=str(sigma_raw.get("locator", "")),
        text_excerpt=str(sigma_raw.get("text_excerpt", "")),
        metadata=sigma_raw.get("metadata") if isinstance(sigma_raw.get("metadata"), dict) else {},
    )
    return OpenKnowledgeRelation(
        relation_id=str(item.get("relation_id", "")),
        head=str(item.get("head", "")),
        head_type=str(item.get("head_type", "OpenEntity")),
        predicate_text=str(item.get("predicate_text", "")),
        tail=str(item.get("tail", "")),
        tail_type=str(item.get("tail_type", "OpenEntity")),
        relation_type=str(item.get("relation_type", "RELATED_TO")),
        evidence_text=str(item.get("evidence_text", "")),
        sigma=sigma,
        confidence=float(item.get("confidence", 0.7) or 0.7),
        properties=item.get("properties") if isinstance(item.get("properties"), dict) else {},
    )


def import_generated_artifacts(args: argparse.Namespace) -> int:
    triples_files = discover_triples(args.inputs, Path(args.artifacts_dir).resolve())
    if args.dry_run:
        print("Selected generated triples:")
        for path in triples_files:
            print("  " + str(path))
        return 0

    if not triples_files:
        raise SystemExit("No triples.jsonl files selected.")

    from kg_construct.exporters.neo4j_exporter import Neo4jExporter

    artifacts = [load_artifact_from_triples(path, validate=args.validate) for path in triples_files]
    exporter = Neo4jExporter(Neo4jConfig(
        uri=args.neo4j_uri,
        username=args.neo4j_user,
        password=args.neo4j_password,
        database=args.neo4j_database,
    ))
    report = exporter.export_all(artifacts)

    print("\n=== Generated KG Neo4j import report ===")
    print(f"triples files: {len(triples_files)}")
    print(f"total triples exported: {report.get('total_triples', 0)}")
    print(f"total open knowledge exported: {report.get('total_open_knowledge', 0)}")
    print(f"errors: {len(report.get('errors', []))}")
    for error in report.get("errors", []):
        print(f"  - {error.get('file')}: {error.get('error')}")
    return 1 if report.get("errors") else 0


# ---------------------------------------------------------------------------
# Optional rebuild mode, kept explicit because it can rerun parsers/LLMs.
# ---------------------------------------------------------------------------


def discover_raw_files(args: argparse.Namespace) -> List[Path]:
    if args.inputs:
        return [Path(f).resolve() for f in args.inputs]

    case_root = Path(args.case_root).resolve()
    step_dir = case_root / "STEP文件"
    if args.step_only:
        if args.all_step:
            candidates = list(step_dir.glob("*.STEP")) + list(step_dir.glob("*.step")) + list(step_dir.glob("*.stp"))
            return sorted({p.resolve(): p for p in candidates}.values())
        return [step_dir / args.assembly_step]

    if args.full_case:
        files: List[Path] = []
        pdf = case_root / "工艺文档.pdf"
        if pdf.exists():
            files.append(pdf)
        files.extend(sorted(case_root.glob("*.jpg")))
        files.extend(sorted(case_root.glob("*.png")))
        step_file = step_dir / args.assembly_step
        if step_file.exists():
            files.append(step_file)
        return files

    raise SystemExit("In --rebuild mode, provide raw files, --step-only, or --full-case.")


def validate_files(files: Iterable[Path]) -> List[str]:
    resolved: List[str] = []
    missing: List[str] = []
    for f in files:
        if f.exists() and f.is_file():
            resolved.append(str(f))
        else:
            missing.append(str(f))
    if missing:
        raise SystemExit("Missing input files:\n  " + "\n  ".join(missing))
    if not resolved:
        raise SystemExit("No input files selected.")
    return resolved


def preflight_step_dependency(files: Iterable[str], enable_step: bool) -> None:
    if not enable_step:
        return
    if not any(Path(f).suffix.lower() in {".step", ".stp", ".stl"} for f in files):
        return
    try:
        import OCC  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "STEP rebuild needs pythonocc-core, but OCC is not importable.\n"
            "Install it first, for example:\n"
            "  conda install -c conda-forge pythonocc-core"
        ) from exc


def rebuild_then_import(args: argparse.Namespace) -> int:
    from kg_construct.pipeline import Pipeline

    selected = validate_files(discover_raw_files(args))
    if args.dry_run:
        print("Selected raw files for rebuild:")
        for path in selected:
            print("  " + path)
        return 0

    enable_pdf = not args.no_pdf and not args.step_only
    enable_image = not args.no_image and not args.step_only
    enable_step = not args.no_step
    enable_llm = not args.no_llm and not args.step_only
    preflight_step_dependency(selected, enable_step)

    config = PipelineConfig(
        output_dir=args.output,
        export_to_neo4j=True,
        enable_pdf=enable_pdf,
        enable_image=enable_image,
        enable_step=enable_step,
        enable_llm_extraction=enable_llm,
        enable_neo4j_export=True,
        debug=args.debug,
        neo4j=Neo4jConfig(uri=args.neo4j_uri, username=args.neo4j_user, password=args.neo4j_password, database=args.neo4j_database),
        llm=LLMConfig(api_key=args.api_key, base_url=args.base_url, model=args.model),
        pdf=PDFConfig(),
        image=ImageConfig(),
        step=STEPConfig(),
        extraction=ExtractionConfig(),
    )
    report = Pipeline(config).run(selected)
    print("\n=== Rebuild + Neo4j import report ===")
    print(f"files: {report.success_count}/{report.total_files} succeeded")
    print(f"neo4j_exported: {report.neo4j_exported}")
    print(f"validation: {report.validation_summary}")
    print(f"output: {config.output_dir}")
    return 0 if report.error_count == 0 and report.neo4j_exported else 1


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    setup_logging(args.debug)
    if args.rebuild:
        sys.exit(rebuild_then_import(args))
    sys.exit(import_generated_artifacts(args))


if __name__ == "__main__":
    main()
