"""Recompute the delivered stage from its raw, immutable records."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
E1 = ROOT / 'raw_runs/e1_closed_loop'
V2 = E1 / 'segmented_v2'
E2 = ROOT / 'raw_runs/e2_paired_ablation/batch_v1'
E3 = ROOT / 'raw_runs/e3_geo_sensitivity'
E4 = ROOT / 'raw_runs/e4_audit_and_blind_pack'
BASE = '70e5a8c00537308028f475a0569caf6c6d125467'
PREFIX = ROOT.relative_to(REPO).as_posix() + '/'
SENSITIVE = re.compile(r'(?i)(?:\bsk-[A-Za-z0-9]{25,}|bearer\s+[A-Za-z0-9_-]{26,}|[a-z]:[/\\]+(?:users|document[s]?|0learn)[/\\])')


def git(*args):
    return subprocess.check_output(['git', '-C', str(REPO), *args], encoding='utf-8').strip()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def artifact(path):
    return {'path': path.relative_to(REPO).as_posix(), 'bytes': path.stat().st_size, 'sha256': digest(path)}


def verify_ref(record):
    path = REPO / record['path']
    assert path.is_file() and digest(path) == record['sha256'], record['path']
    if 'bytes' in record:
        assert path.stat().st_size == record['bytes'], record['path']


def collect():
    entries = []
    for case in ('vise', 'battery'):
        for arm in ('B1', 'B2', 'M3'):
            records = [read(path) for path in sorted((E1 / 'runs').glob(f'{case}-{arm.lower()}-*/result.json'))]
            times = [run['wall_s'] for run in records]
            entries.append({'case': case, 'arm': arm, 'planned_n': 3, 'actual_n': len(records), 'runs': records,
                            'states': dict(Counter(run['status'] for run in records)), 'schema_arrivals': sum(run['schema_arrivals'] for run in records),
                            'evidence_arrivals': sum(len(run['iterations']) for run in records),
                            'geometry_arrivals': sum(run['geometry_arrivals'] for run in records),
                            'feedback_updates': sum(run['feedback_updates'] for run in records),
                            'coverage_observations': [item['coverage'] for run in records for item in run['iterations']],
                            'wall_s_range': [min(times), max(times)] if times else None,
                            'wall_s_mean': statistics.mean(times) if times else None,
                            'wall_s_sample_variance': statistics.variance(times) if len(times) > 1 else None})
    return entries


def verify_pilots(groups):
    protocol = read(E1 / 'protocol.json')
    locked = read(E1 / 'pilot_lock.json')
    for item in locked['files']:
        verify_ref(item)
    total = Counter()
    for group in groups:
        expected = int(group['arm'] == 'M3')
        assert group['actual_n'] == expected
        if not expected:
            continue
        run, = group['runs']
        for item in [run['input_manifest'], *run['protocol_sources'], run['schema']]:
            verify_ref(item)
        root = E1 / 'runs' / f"{run['case']}-m3-01"
        frozen = read(REPO / run['input_manifest']['path'])
        for item in [frozen['step'], *frozen['artifacts']]:
            verify_ref(item)
        traces = [read(path) for path in sorted((root / 'http').glob('*.json'))]
        assert len(traces) == run['http_attempts'] == 5 and run['repeat'] == 1 and run['status'] == 'Blocked'
        assert not (run['schema_arrivals'] or run['geometry_arrivals'] or run['feedback_updates'] or run['iterations'])
        actual = Counter()
        for trace in traces:
            assert trace['http_status'] == 200 and trace['response']['model'] == protocol['model']
            request = trace['request']
            assert all(request[key] == protocol[key] for key in ('model', 'temperature', 'thinking'))
            usage = trace['response']['usage']
            actual.update(dict(input=usage['prompt_tokens'], output=usage['completion_tokens'],
                               cache_hit=usage['prompt_cache_hit_tokens'], cache_miss=usage['prompt_cache_miss_tokens']))
            if trace['stage'] in ('planning_candidate', 'schema_recovery'):
                assert trace['response']['choices'][0]['finish_reason'] == 'length'
                assert usage['completion_tokens'] == request['max_tokens'] == protocol['candidate_max_tokens']
        assert result_dict(actual) == run['usage']
        assert actual['input'] <= protocol['input_token_limit'] and actual['output'] <= protocol['output_token_limit']
        assert run['wall_s'] <= protocol['wall_s'] and run['http_attempts'] <= protocol['request_limit']
        total.update(actual)
    return total


def result_dict(values):
    return {key: values[key] for key in ('input', 'output', 'cache_hit', 'cache_miss')}


def continued_metrics():
    totals = Counter()
    cases = []
    for item in read(V2 / 'lock.json')['files']:
        verify_ref(item)
    for case in ('vise', 'battery'):
        folder = V2 / 'runs' / f'{case}-m3-01'
        row = read(folder / 'result.json')
        assert row['status'] == 'Blocked' and not (row['iterations'] or row['schema_arrivals'] or row['geometry_arrivals'])
        for key in ('input_manifest', 'protocol_lock'):
            verify_ref(row[key])
        traces = [read(path) for path in sorted((folder / 'http').glob('*.json'))]
        assert len(traces) == row['http_attempts'] == 5
        usage = Counter()
        finish_reasons = Counter()
        for trace in traces:
            assert trace['http_status'] == 200 and trace['response']['model'] == 'deepseek-flash'
            assert trace['request']['temperature'] == 0 and trace['request']['thinking'] == {'type': 'disabled'}
            finish = trace['response']['choices'][0]['finish_reason']
            finish_reasons[finish] += 1
            if trace['stage'] == 'planning_skeleton':
                assert finish == 'stop'
            u = trace['response']['usage']
            usage.update(dict(input=u['prompt_tokens'], output=u['completion_tokens'], cache_hit=u['prompt_cache_hit_tokens'], cache_miss=u['prompt_cache_miss_tokens']))
        assert result_dict(usage) == row['usage']
        totals.update(usage)
        errors = [read(path)['error'] for path in sorted((folder / 'candidate-00').glob('*-error.json'))]
        assert len(errors) == 2
        cases.extend([{'case': case, 'arm': arm, 'actual_n': 0, 'planned_n': 3} for arm in ('B1', 'B2')])
        cases.append({'case': case, 'arm': 'M3', 'actual_n': 1, 'planned_n': 3, 'sample_variance': None, 'run': row,
                      'errors': errors, 'request_finish_reasons': dict(finish_reasons)})
    fee = (totals['cache_hit']*.003 + totals['cache_miss']*.15 + totals['output']*.60) / 1_000_000
    fixture = read(V2 / 'fixture/result.json')
    assert fixture['passed'] and len(fixture['rejected_mutations']) == 2
    assert read(V2 / 'synthetic_occ.json')['status'] == 'Rejected'
    return {'conditions': cases, 'attention': 'both new independent M3 repeats stopped at the locked wire contract',
            'usage': result_dict(totals), 'offpeak_peak_usd': [fee, 2*fee], 'synthetic_fixture': fixture}


def offline_metrics():
    fixtures = read(E2 / 'manifest.json')['fixtures']
    assert len(fixtures) == 13 and sum(f['release_permitted'] for f in fixtures) == 2
    for fixture in fixtures:
        for key in ('candidate', 'path', 'baseline_reference'):
            verify_ref(fixture[key])
    e2 = {'status': 'evidence_mode_executed', 'freeze_count': len(fixtures)}
    records = [row for case in ('vise','battery') for row in read(E2 / f'R2_{case}_results.json')['records']]
    assert {row['fixture'] for row in records} == {row['id'] for row in fixtures}
    e2['native_R2_confusion'] = dict(Counter(row['classification'] for row in records))
    if (E2 / 'results.json').exists():
        paired = read(E2 / 'results.json')
        e2.update(status='paired_executed', results=paired)
        assert len(paired['fixtures']) == 13
        for mode, matrix in paired['confusion'].items():
            assert matrix == dict(Counter(item['trials'][mode]['category'] for item in paired['fixtures']))
    rows = read(E3 / 'sensitivity.json')
    assert len(rows['rows']) == 45
    return e2, rows


def metrics():
    groups = collect()
    tokens = verify_pilots(groups)
    cost = (tokens['cache_hit'] * .003 + tokens['cache_miss'] * .15 + tokens['output'] * .60) / 1_000_000
    a4 = read(E4 / 'provenance_audit.json')
    files = []
    for path in sorted(ROOT.rglob('*')):
        relative = path.relative_to(ROOT)
        if (set(relative.parts) & {'runtime', '__pycache__', 'node_modules'} or any(part.endswith('.tmp') for part in relative.parts)
                or relative.name in ('metrics_summary.json', 'remote_verification.json')):
            continue
        if not path.is_file():
            continue
        assert not any(name == '.env' or name.startswith('.env.') for name in relative.parts), relative.as_posix()
        if path.suffix in ('.json', '.jsonl', '.csv', '.md'):
            assert not SENSITIVE.search(path.read_text(encoding='utf-8-sig')), relative.as_posix()
        files.append(artifact(path))
    e2, e3 = offline_metrics()
    return {'baseline': BASE, 'branch': 'exp/2026-12-aei-experiments', 'delivery': 'segmented_stage_stopped_before_online_expansion',
            'e1': {'states_by_condition': groups, 'usage': result_dict(tokens), 'offpeak_peak_usd': [cost, 2 * cost],
                   'successive_request_counts': {'http_200': 10, 'length_truncations': 4, 'complete_subagent_responses': 6}},
            'e1_segmented': continued_metrics(), 'e2': e2, 'e3': e3,
            'e4': {'status': 'executed', 'fixed_reference_items': len(a4['fixed_items']),
                   'cad_pair_counts': dict(Counter(row['case'] for row in a4['cad_pair_crosswalk'])),
                   'references_by_case': a4['references_by_case'], 'candidate_crosswalk_unknowns': a4['unknown_pair_count'],
                   'projected_battery_edges': sum(item['category'] == 'assembly_precedence' and bool(item['kg_traceable_derivation'])
                                                  for item in a4['fixed_items']), 'blind_items': 95}, 'artifacts': files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--write', action='store_true')
    args = parser.parse_args()
    with (E4 / 'blind_review_95_items.csv').open(encoding='utf-8-sig', newline='') as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len({row['序号'] for row in rows}) == 95
    assert all(not row['工艺人员甲评分'] and not row['工艺人员乙评分'] for row in rows)
    assert Counter(row['产品'] for row in rows) == {'虎钳': 65, '电池': 30}
    assert all(name.startswith(PREFIX) for name in git('diff', '--name-only', BASE).splitlines())
    assert all(name.startswith(PREFIX) for name in git('ls-files', '--others', '--exclude-standard').splitlines())
    if args.check:
        subprocess.run([sys.executable, '-B', '-X', 'utf8', str(E4 / 'audit.py'), '--check'], check=True)
        subprocess.run([sys.executable, '-B', '-X', 'utf8', str(E3 / 'checkpoint.py'), '--check'], check=True)
    data = metrics()
    manifest = ROOT / 'metrics_summary.json'
    if args.write:
        manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    else:
        assert read(manifest) == data
        print(f"Verified both E1 protocol cohorts, E2 fixtures, E3 measurements, E4 blind review and {len(data['artifacts'])} artifact hashes")


if __name__ == '__main__':
    main()
