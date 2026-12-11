"""Re-use the first batch's sampled Boolean and gap measurement for S6."""

import argparse
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geometry import REPO, STEP, archived, clearance, load_json, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    config = folder / "battery_s6_config.json"
    mapping = folder.parent / "paths.json"
    ids = load_json(mapping)["battery"]["occurrence_indices"]
    candidate = load_json(config)
    source = REPO / STEP["battery"]
    loaded = perf_counter()
    raw = archived.load_step_occurrences(source)
    load_s = perf_counter() - loaded
    assert len(raw) == len(ids) == 19
    shapes = {node_id: raw[f"occurrence-{index}"] for node_id, index in ids.items()}
    started = perf_counter()
    report = archived.evaluate_candidate(candidate, shapes, candidate["sampling"])
    report["interference_wall_s"] = perf_counter() - started
    report["clearance"] = clearance(report, shapes)
    report.update(run_id=candidate["candidate_id"], wall_s=perf_counter() - started, step_load_s=load_s,
                  step_path=STEP["battery"], step_sha256=archived.sha256(source),
                  config_path=config.relative_to(REPO).as_posix(), config_sha256=archived.sha256(config),
                  mapping_path=mapping.relative_to(REPO).as_posix(), mapping_sha256=archived.sha256(mapping),
                  occurrence_count=len(raw), candidate_definition=candidate)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, report)
    print(report["run_id"], report["status"], report["sample_count"], report["wall_s"])


if __name__ == "__main__":
    main()
