"""Freeze five paths and recompute grid/threshold sensitivity from unfiltered pairs."""

import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
E1 = HERE.parent / 'e1_closed_loop'
INDIN = REPO / 'experiments/2026-12-indin-experiments/raw_runs'
THRESHOLDS = (1e-7, 1e-6, 1e-5)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def dump(path, record):
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def ref(path):
    return {'path': path.relative_to(REPO).as_posix(), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def grids(travel):
    n = int(travel * 2)
    assert n / 2 == travel
    return {'baseline_1mm': list(range(n, -1, -2)), 'fine_0_5mm': list(range(n, -1, -1)),
            'phase_plus_0_5mm': [n, *range(n - 1, 0, -2), 0]}


def registration():
    shared = INDIN / 'paths.json'
    archive = REPO / 'src/vise/harness/config/vise_interference_candidates.json'
    isolation = INDIN / 'p2/battery_s6_config.json'
    common = load(shared)
    original = load(archive)
    vg1 = {**original['candidates'][0], 'sampling': original['sampling']}
    rows = [('V-G1', 'vise', vg1, archive)]
    for ident, case in (('V-G3', 'vise'), ('V-G4a', 'vise'), ('B-G1-S5', 'battery')):
        row = next(item for item in common[case]['candidates'] if item['candidate_id'] == ident)
        rows.append((ident, case, row, shared))
    rows.append(('B-G1-S6', 'battery', load(isolation), isolation))
    result = []
    for ident, case, path, source in rows:
        sample = path['sampling']
        g = grids(sample['travel_mm'])
        entry = {'id': ident, 'case': case, 'source': ref(source), 'axis': sample['start_offset_axis'],
                 'terminal_pose': 'nominal authored STEP world placement', 'static': path['static_part_ids'],
                 'moving': path['moving_part_ids'], 'offsets_mm': [idx / 2 for idx in g['fine_0_5mm']],
                 'grids_half_mm': g, 'threshold_mm3': 1e-6, 'stop_at_hit': False}
        result.append(entry)
    return result


def score(path, poses, shape):
    rows = []
    n_pairs = len(path['moving']) * len(path['static'])
    for grid, offsets in path['grids_half_mm'].items():
        for threshold in THRESHOLDS:
            first = None
            peak = 0.0
            incomplete = 0
            for idx in offsets:
                k = idx / 2
                observed = poses.get(k, [])
                incomplete += int(len(observed) != n_pairs or any(pair['boolean_done'] is False for pair in observed))
                hits = [pair for pair in observed if pair['boolean_done'] and pair['volume_mm3'] > threshold]
                if hits and first is None:
                    first = {'offset_mm': k, 'sample_index_union': hits[0]['sample_index'], 'translation_mm': hits[0]['translation_mm'],
                             'pairs': [[pair['static'], pair['moving'], pair['volume_mm3']] for pair in hits]}
                peak = max(peak, sum(pair['volume_mm3'] for pair in hits))
            complete = incomplete == 0
            rows.append({'path': path['id'], 'grid': grid, 'threshold_mm3': threshold,
                         'status': 'Rejected' if first else 'Accepted' if complete else 'Held',
                         'expected_samples': len(offsets), 'incomplete_samples': incomplete,
                         'peak_mm3': peak if complete else None, 'peak_observed_mm3': peak if poses else None,
                         'first_collision': first, 'union_boolean_wall_s': shape.get('wall_s'),
                         'union_expected_samples': len(path['offsets_mm'])})
    baseline = next(row for row in rows if row['grid'] == 'baseline_1mm' and row['threshold_mm3'] == 1e-6)
    for row in rows:
        peak = row['peak_mm3']
        row['peak_delta_from_baseline_mm3'] = None if peak is None or baseline['peak_mm3'] is None else peak - baseline['peak_mm3']
        first, standard = row['first_collision'], baseline['first_collision']
        row['first_offset_delta_from_baseline_mm'] = None if not (first and standard) else first['offset_mm'] - standard['offset_mm']
    return rows


def aggregate(paths):
    observations = []
    audit = []
    for path in paths:
        directory = HERE / path['id']
        raw = directory / 'pairs.jsonl'
        poses = defaultdict(list)
        unreadable = 0
        if raw.exists():
            with raw.open(encoding='utf-8') as stream:
                for line in stream:
                    try:
                        row = json.loads(line)
                        poses[row['offset_mm']].append(row)
                    except (ValueError, KeyError):
                        unreadable += 1
        shape = load(directory / 'solver.json') if (directory / 'solver.json').exists() else {}
        rows = score(path, poses, shape)
        observations.extend(rows)
        pairs = [row for group in poses.values() for row in group]
        audit.append({'path': path['id'], 'pairs_saved': len(pairs), 'pruned': sum(pair['pruned'] for pair in pairs),
                      'failed_pairs': sum(pair['boolean_done'] is False for pair in pairs), 'unreadable_lines': unreadable,
                      'union_samples_seen': len(poses), 'wall_s': shape.get('wall_s'),
                      'stable_status_count': sum(row['status'] == rows[1]['status'] and not row['incomplete_samples'] for row in rows),
                      'comparisons': len(rows), 'endpoint_observations': poses.get(0.0)})
    return {'rows': observations, 'audit': audit, 'configuration': ref(HERE / 'paths.json')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze', action='store_true')
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    manifest = HERE / 'paths.json'
    if args.freeze:
        assert not manifest.exists()
        dump(manifest, registration())
    paths = load(manifest)
    assert paths == registration()
    if args.run:
        for path in paths:
            directory = HERE / path['id']
            directory.mkdir(exist_ok=True)
            if (directory / 'solver.json').exists():
                continue
            dump(directory / 'path.json', path)
            try:
                process = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(E1 / 'geometry_engine.py'), path['case'], str(directory)],
                                         timeout=3600, capture_output=True, check=False)
                if process.returncode:
                    dump(directory / 'execution_failure.json', {'exit_code': process.returncode})
            except subprocess.TimeoutExpired:
                dump(directory / 'execution_failure.json', {'status': 'Held', 'reason': '3600 s path cap'})
        data = aggregate(paths)
        dump(HERE / 'sensitivity.json', data)
        with (HERE / 'sensitivity.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(data['rows'][0]), lineterminator='\n')
            writer.writeheader()
            for row in data['rows']:
                writer.writerow({**row, 'first_collision': json.dumps(row['first_collision'], ensure_ascii=False)})
    if args.check:
        assert aggregate(paths) == load(HERE / 'sensitivity.json')


if __name__ == '__main__':
    main()
