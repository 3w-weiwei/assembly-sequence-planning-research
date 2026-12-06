"""Rebuild case results from saved evidence without online services."""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

from verify_archive import ROOT, artifact, check, load_json


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rebuild_vise(output):
    harness = ROOT / "src/vise/harness"
    sys.path.insert(0, str(harness))
    spec = importlib.util.spec_from_file_location(
        "vise_case_builder", harness / "scripts/build_vise_case_result.py"
    )
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    plan = builder.build_plan(interference_report_path=artifact("vise", "V05"))
    gate = builder.validate_assembly_plan(plan, mutate=True)
    check(not gate.issues, "The offline vise plan has new evidence gate issues")
    check(not builder.has_cycle(plan), "The offline vise plan has a constraint cycle")
    write_json(output / "vise_plan.json", plan.model_dump(mode="json"))
    write_json(output / "evidence_gate_report.json", gate.model_dump(mode="json"))
    write_json(output / "evaluation_metrics.json", builder.compute_metrics(plan, gate))


def rebuild_battery(output):
    cad_evidence = artifact("battery", "B05")
    subprocess.run(
        [
            sys.executable, "-B", str(ROOT / "src/battery/harness/scripts/build_battery_case_result.py"),
            "--html", str(ROOT / "data/raw/battery/作业指导书/作业指导书.html"),
            "--cad-evidence", str(cad_evidence),
            "--cad-evidence-dir", str(cad_evidence.parent),
            "--output-dir", str(output),
        ],
        cwd=ROOT,
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("vise", "battery"))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    if args.case == "vise":
        rebuild_vise(output)
        alias = "V02"
    else:
        rebuild_battery(output)
        alias = "B02"
    old = load_json(artifact(args.case, alias))
    new = load_json(output / "evaluation_metrics.json")
    if args.case == "vise":
        # The supplied repository-relative report resolves to a different absolute path.
        old_candidate = old["geometric_feasibility_gate"]["rejected_initial_candidate"]
        new_candidate = new["geometric_feasibility_gate"]["rejected_initial_candidate"]
        check(Path(new_candidate["report_path"]) == artifact("vise", "V05"), "Wrong vise report input")
        old_candidate.pop("report_path")
        new_candidate.pop("report_path")
    mismatch = sorted(key for key in set(old) | set(new) if old.get(key) != new.get(key))
    check(not mismatch, f"{args.case}: changed metric fields {', '.join(mismatch)}")
    print(f"{args.case}: all {len(new)} archived metric groups match")


if __name__ == "__main__":
    main()
