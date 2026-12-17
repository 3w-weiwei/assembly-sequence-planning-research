"""Record content identities for immutable inputs and offline evaluation references."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from xml.etree import ElementTree
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
P = 'experiments/2026-12-indin-experiments/raw_runs'
BASE = '70e5a8c00537308028f475a0569caf6c6d125467'


def git(*args):
    return subprocess.check_output(['git', '-C', str(REPO), *args], encoding='utf-8').strip()


def record(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'path': path.relative_to(REPO).as_posix(), 'bytes': path.stat().st_size, 'sha256': digest}


def explicit(*paths):
    return [record(REPO / path) for path in paths]


def aliases(case, names):
    refs = [next((REPO / 'results' / case).rglob(f'{name}_*')) for name in names.split()]
    for path in refs:
        if path.suffix == '.json':
            json.loads(path.read_text(encoding='utf-8-sig'))
    return [record(path) for path in refs]


def input_files(case, runs):
    raw = REPO / 'data/raw' / case
    paths = sorted(path for path in raw.rglob('*') if path.is_file())
    step = next(raw.glob('*_complete.STEP')) if case == 'vise' else raw / 'zongzhuang.STEP'
    graph = REPO / 'data/processed' / case / 'neo4j/graph.json'
    snapshot = json.loads(graph.read_text(encoding='utf-8-sig'))
    tracked = git('-c', 'core.quotepath=false', 'ls-files', '--', f'src/{case}/harness', f'src/{case}/only_viewer').splitlines()
    diffs = []
    for name in tracked:
        local = runs / case / Path(name).relative_to(f'src/{case}')
        if not local.is_file() or hashlib.sha256(local.read_bytes()).hexdigest() != record(REPO / name)['sha256']:
            diffs.append(name)
    return {'canonical_step': record(step), 'raw_sources': [record(path) for path in paths if path != step],
            'runtime_tracked_files': len(tracked), 'runtime_missing_or_changed': diffs,
            'archived_kg': {**record(graph), 'nodes': len(snapshot['nodes']), 'relationships': len(snapshot['edges'])},
            'original_tool_and_gate_files': explicit(*(f'src/{case}/harness/src/agent/{name}.py' for name in
                ('cad_agent', 'cad_tools', 'kg_tools', 'visual_evidence_subagent', 'assembly_plan_schema',
                 'evidence_gate', 'evidence_gate_tools')), f'src/{case}/only_viewer/mcp-server.js')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case_runtime_root', type=Path)
    args = parser.parse_args()
    assert git('rev-parse', 'HEAD') == BASE
    assert git('branch', '--show-current') == 'exp/2026-12-aei-experiments'
    manuscript = REPO / 'manuscript/current/2026-11-03-annotated.docx'
    with ZipFile(manuscript) as doc:
        for name in ('word/document.xml', 'word/comments.xml'):
            ElementTree.fromstring(doc.read(name))
    source_table = REPO / P / 'p2/source_contribution.json'
    fixed_count = len(json.loads(source_table.read_text(encoding='utf-8'))['observations'])
    assert fixed_count == 70
    out = {
        'root': '<repo>', 'baseline': BASE, 'branch': git('branch', '--show-current'),
        'manuscript_and_handoff': explicit(manuscript.relative_to(REPO), 'docs/HANDOFF.md',
            'docs/METHOD-AND-EVIDENCE.md', 'docs/REPRODUCE.md'),
        'e1_planning_input_candidates': {case: input_files(case, args.case_runtime_root) for case in ('vise', 'battery')},
        'p3_reference_only': explicit(*(f'{P}/p3_online/{name}' for name in ('run.py', 'common.py', 'native.py',
            'provider.py', 'geo.py', 'continue_native.py', 'assembly_plan.schema.json', 'evaluate_online_comparison.py',
            'online_comparison.csv'))),
        'e2_reference_only': {'vise': aliases('vise', 'V01 V02 V03 V04 V05 V06 V08 V10 V11 V32 V33 V34') +
            explicit('results/vise/paper-review-plan.json'), 'battery': aliases('battery', 'B01 B02 B03 B04 B05 B22 B23')},
        'e3_registration_and_history': explicit('src/vise/harness/config/vise_interference_candidates.json',
            'src/vise/harness/src/cad/occ_interference.py', 'src/vise/harness/scripts/run_vise_interference.py',
            *(f'{P}/{name}' for name in ('paths.json', 'geometry.py', 'geometry_table.csv',
              'geometry/V-G1.json', 'geometry/V-G2.json', 'geometry/V-G3.json',
              'geometry_parallel_retry/V-G4a.json', 'geometry_independent/V-G4b.json',
              'p2/battery_s6_config.json', 'p2/B-G1-S6.json'))),
        'e4_fixed_reference_count': fixed_count,
        'e4_reference_only': explicit(*(f'{P}/p2/{name}' for name in ('reference.json', 'source_contribution.csv',
            'source_contribution.json', 'source_contribution.py'))),
    }
    (HERE / 'input_manifest.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
