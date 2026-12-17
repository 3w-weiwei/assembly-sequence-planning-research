"""Compute new OCC intersections once for each requested rigid-translation pose."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
INDIN = REPO / 'experiments/2026-12-indin-experiments/raw_runs'
sys.path.insert(0, str(INDIN))
from geometry import STEP, _bbox, _normalized_axis, archived, parallel_common
import OCC


def solve(case, spec, output):
    start = time.perf_counter()
    path = REPO / STEP[case]
    raw = archived.load_step_occurrences(path)
    first = {'vise': 2, 'battery': 3}[case]
    parts = dict(zip((f'node-{number}' for number in range(first, first + len(raw))), raw.values()))
    axis = _normalized_axis(spec['axis'])
    static = {name: parts[name] for name in spec['static']}
    moving = {name: parts[name] for name in spec['moving']}
    assert static and moving and static.keys().isdisjoint(moving)
    static_boxes = {name: _bbox(shape) for name, shape in static.items()}
    intersection = parallel_common
    first_hit = None
    failed = 0
    peak = 0.0
    actual = 0
    with (output / 'pairs.jsonl').open('x', encoding='utf-8') as stream:
        for index, offset in enumerate(spec['offsets_mm']):
            delta = [v * offset for v in axis]
            at_pose = {key: archived.translated_shape(shape, tuple(delta)) for key, shape in moving.items()}
            sample_volume = 0.0
            hits = []
            for moving_id, shape in at_pose.items():
                bbox = _bbox(shape)
                for fixed_id, fixed in static.items():
                    pruned = static_boxes[fixed_id].IsOut(bbox)
                    done, volume = (None, 0.0) if pruned else intersection(fixed, shape)
                    failed += int(done is False)
                    row = {'sample_index': index, 'offset_mm': offset, 'translation_mm': delta, 'static': fixed_id,
                           'moving': moving_id, 'pruned': pruned, 'boolean_done': done,
                           'volume_mm3': None if done is False else volume}
                    stream.write(json.dumps(row, separators=(',', ':')) + '\n')
                    if done and volume > spec['threshold_mm3']:
                        sample_volume += volume
                        hits.append({'static': fixed_id, 'moving': moving_id, 'volume_mm3': volume})
            stream.flush()
            actual += 1
            peak = max(peak, sample_volume)
            if hits and first_hit is None:
                first_hit = {'sample_index': index, 'offset_mm': offset, 'translation_mm': delta, 'pairs': hits}
            if hits and spec['stop_at_hit']:
                break
    result = {'status': 'Rejected' if first_hit else 'Held' if failed else 'Accepted', 'case': case,
              'step_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'occ': OCC.VERSION,
              'kernel_method': 'BRepAlgoAPI_Common one Build, parallel, default fuzzy, bbox pruning',
              'first_collision': first_hit, 'peak_observed_mm3': peak, 'failed_pairs': failed, 'samples_executed': actual,
              'samples_registered': len(spec['offsets_mm']), 'complete_grid': actual == len(spec['offsets_mm']),
              'wall_s': time.perf_counter() - start}
    (output / 'solver.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=STEP)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    solve(args.case, json.loads((args.output / 'path.json').read_text(encoding='utf-8')), args.output)
