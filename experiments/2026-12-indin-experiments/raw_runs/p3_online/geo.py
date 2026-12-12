"""Execute one registered rigid-translation check from the online GeoGate hook."""

import argparse
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geometry import REPO, STEP, archived, load_json, occ_interference, parallel_common, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=STEP)
    parser.add_argument('path', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    candidate = load_json(args.path)
    model = REPO / STEP[args.case]
    start = perf_counter()
    raw = archived.load_step_occurrences(model)
    from common import CASES
    assert len(raw) == CASES[args.case]['part_count']
    first_id = 2 if args.case == 'vise' else 3
    occurrences = {f'node-{first_id + index}': shape for index, shape in enumerate(raw.values())}
    with patch.object(occ_interference, '_intersection_volume', side_effect=parallel_common):
        result = archived.evaluate_candidate(candidate, occurrences, candidate['sampling'])
    result.update(step_sha256=archived.sha256(model), candidate_sha256=archived.sha256(args.path),
                  wall_s=perf_counter() - start, absolute_minimum_gap_mm=None,
                  gap_reason='Online gate sampled common volume only; no separate extrema pass')
    write_json(args.output, result)


if __name__ == '__main__':
    main()
