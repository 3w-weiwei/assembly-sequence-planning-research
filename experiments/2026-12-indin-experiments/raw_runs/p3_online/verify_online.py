"""Verify P0–P2 byte preservation, P3 hashes and staged additions."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from common import CASES, HERE, REPO, read, ref, sha

RAW = HERE.parent
DELIVERY = RAW.parent
PREFIX = DELIVERY.relative_to(REPO).as_posix()
BASELINE = '48e6240a7c85c5caf5eaf4e843a72c5a85ef3b51'
sys.path.insert(0, str(RAW))
from check_staged import issue, known_values


def git(*args):
    return subprocess.check_output(['git', '-C', str(REPO), *args], stderr=subprocess.PIPE)


def current():
    data = json.loads(git('show', f'{BASELINE}:{PREFIX}/metrics_summary.json'))
    old = data['artifacts'] + data['inputs']
    for item in old:
        p = (REPO / item['path']).resolve()
        assert p.is_relative_to(REPO) and sha(p.read_bytes()) == item['sha256'], item['path']
    evidence = [ref(path) for path in sorted(HERE.rglob('*')) if path.is_file() and '__pycache__' not in path.parts]
    old_paths = {item['path'] for item in data['artifacts']}
    new_paths = {item['path'] for item in evidence}
    raw_paths = {p.relative_to(REPO).as_posix() for p in RAW.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    assert raw_paths == old_paths | new_paths
    data['artifacts'].extend(evidence)
    paths = [REPO / 'src' / case / 'harness' / path for case in CASES for path in (
        'start_server.py', 'src/agent/cad_agent.py', 'src/agent/cad_tools.py', 'src/agent/agent_mode.py',
        'src/agent/assembly_plan_schema.py', 'src/agent/evidence_gate_tools.py', 'src/agent/evidence_gate.py',
        'src/agent/clamping_subagent.py', 'src/agent/visual_evidence_subagent.py', 'src/agent/knowledge_retrieval_subagent.py')]
    known = {item['path'] for item in data['inputs']}
    referenced = [ref(p) for p in paths]
    for artifact in HERE.glob('runs/*/input.json'):
        for item in read(artifact)['input_files']:
            assert sha((REPO / item['path']).read_bytes()) == item['sha256'], item['path']
            referenced.append(item)
    for item in referenced:
        if item['path'] not in known:
            data['inputs'].append(item)
            known.add(item['path'])
    data['p3_online'] = {'parent': BASELINE, 'requested_model': 'deepseek-flash',
                         'official_deployment_version': 'DeepSeek-V4.1-Flash-1017', 'temperature': 0,
                         'thinking': 'disabled', 'source_steps': {case: CASES[case]['part_count'] for case in CASES},
                         'preflights': [ref(path) for path in sorted(HERE.glob('runs/*-preflight-*/status.json'))],
                         'comparison': ref(HERE / 'online_comparison.json'), 'table': ref(HERE / 'online_comparison.csv')}
    parsed = read(HERE / 'online_comparison.json')
    data['p3_online']['groups'] = [{key: row[key] for key in ('case', 'arm', 'attempt_count', 'valid_plan_count')}
                                  for row in parsed['groups']]
    return data


def inspect_staged(data, local_config):
    changed = [value.decode('utf-8') for value in git('diff', '--cached', '--name-only', '-z').split(b'\0') if value]
    assert changed
    values = known_values(local_config)
    if exact_model_value := os.environ.pop('STEP_PROCESS_LLM_API_KEY', None):
        values.add(exact_model_value.encode())
    private = re.compile(rb'(?i)(?:[cd]:[/\\]+Users[/\\]+[^\s"/\\]+|[cd]:[/\\]+[^\s"]+\.dpapi\b)')
    for path in changed:
        assert path in {PREFIX + '/SUMMARY.md', PREFIX + '/metrics_summary.json'} or path.startswith(PREFIX + '/raw_runs/p3_online/'), path
        assert all(not part.lower().startswith('.env') and part not in {'node_modules', '__pycache__'}
                   for part in Path(path).parts)
        payload = git('show', ':' + path)
        if path.endswith('.png'):
            assert payload.startswith(b'\x89PNG\r\n\x1a\n') and len(payload) <= 2_000_000
            if any(token in payload for token in values):
                raise SystemExit(f'Possible secret bytes in image: {path}')
            continue
        if any(token in payload for token in values) or issue(payload, values) or private.search(payload):
            raise SystemExit(f'Potential sensitive content in staged file: {path}')
        assert b'\0' not in payload and len(payload) <= 5_000_000, path
    diff = git('diff', '--cached', '--no-ext-diff', '--binary')
    added = b'\n'.join(line[1:] for line in diff.splitlines() if line.startswith(b'+') and not line.startswith(b'+++'))
    assert issue(added, values) is None and not private.search(added), 'Potential sensitive material in cached diff'
    for item in data['artifacts']:
        assert sha(git('show', ':' + item['path'])) == item['sha256'], item['path']
    print(f'Audited {len(changed)} staged files and {len(data["artifacts"])} indexed artifact hashes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--staged', action='store_true')
    parser.add_argument('--local-config', type=Path)
    args = parser.parse_args()
    data = current()
    path = DELIVERY / 'metrics_summary.json'
    if args.check or args.staged:
        assert read(path) == data
        print(f'Checked {len(data["inputs"])} source inputs and {len(data["artifacts"])} raw outputs')
    else:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if args.staged:
        inspect_staged(data, args.local_config)


if __name__ == '__main__':
    main()
