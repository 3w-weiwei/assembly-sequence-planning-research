"""E1/E2 admission and real native evidence and OCC gate wrappers."""

from collections import Counter
from copy import deepcopy
import hashlib
import math
import os
from pathlib import Path
import subprocess
import time

from assets import CASES, HERE, REPO, dump, ref
from transport import packed, read


def coverage(case, plan):
    first = {'vise': 2, 'battery': 3}[case]
    required = {f'node-{i}' for i in range(first, first + CASES[case]['part_count'])}
    steps = plan['sequence_steps']
    count = Counter(x for step in steps for x in step.get('interface_spec', {}).get('moving_part_ids', []))
    node_ids = {node['node_id'] for node in plan['constraint_dag'].get('nodes', [])}
    edges = plan['constraint_dag'].get('edges', [])
    hard = [(edge['source'], edge['target']) for edge in edges if edge.get('is_hard_constraint') or edge.get('constraint_strength') == 'hard']
    import graphlib
    topo = graphlib.TopologicalSorter({node: {a for a, b in hard if b == node} for node in node_ids})
    try:
        tuple(topo.static_order())
        acyclic = True
    except graphlib.CycleError:
        acyclic = False
    return {'covered': len(required & count.keys()), 'denominator': len(required), 'missing': sorted(required - count.keys()),
            'duplicate': sorted(key for key, n in count.items() if n > 1), 'unregistered': sorted(count.keys() - required),
            'steps': len(steps), 'hard_edges': len(hard), 'soft_edges': sum(edge.get('constraint_strength') == 'soft' for edge in edges),
            'dangling_edges': [[edge['source'], edge['target']] for edge in edges if not {edge['source'], edge['target']} <= node_ids],
            'hard_acyclic': acyclic, 'duplicate_step_id': len({step['step_id'] for step in steps}) != len(steps)}


def evidence(plan, output):
    from src.agent.evidence_gate import EvidenceGate
    from src.agent.assembly_plan_schema import AssemblyPlanningResult

    started = time.monotonic()
    native = AssemblyPlanningResult.model_validate(plan)
    report = EvidenceGate().validate_plan(native, mutate=True).model_dump(mode='json')
    report['wall_s'] = time.monotonic() - started
    dump(output / 'evidence_gate.json', report)
    dump(output / 'native_gate_plan.json', native.model_dump(mode='json'))
    return report


def path_from_plan(case, plan, config):
    focus, expected_base, nominal, travel = {
        'vise': ('node-4', 'node-2', [1.0, 0.0, 0.0], 160),
        'battery': ('node-21', None, [0.0, 1.0, 0.0], 30),
    }[case]
    start = {'vise': 2, 'battery': 3}[case]
    tracked = {f'node-{i}' for i in range(start, start + CASES[case]['part_count'])}
    placed = set()
    for step in plan['sequence_steps']:
        info = step.get('interface_spec', {})
        moving = set(info.get('moving_part_ids', []))
        bases = set(info.get('base_part_ids', []))
        if focus not in moving:
            placed.update(moving & tracked)
            continue
        static = placed - moving
        if not static or not moving <= tracked or not bases <= placed or expected_base and expected_base not in static:
            return None, 'The candidate lacks registered installed supports for the selected physical interface.'
        if case == 'battery' and moving != {focus}:
            return None, 'The battery nominated interface requires an independently moving isolation plate.'
        model_dir = info.get('pose_requirement', {}).get('approach_direction') or step.get('direction')
        # Battery S6 is checked on its registered approach to the nominal STEP placement.
        direction = nominal if case == 'battery' else model_dir or nominal
        magnitude = math.hypot(*direction)
        if magnitude < 1e-9:
            return None, 'Zero candidate approach vector.'
        axis = [a / magnitude for a in direction]
        offsets = [float(i) for i in range(travel, -1, -1)]
        return {'step_id': step['step_id'], 'moving': sorted(moving), 'static': sorted(static),
                'axis': [-x for x in axis], 'assembly_direction': axis, 'terminal_pose': 'as-authored STEP placement',
                'threshold_mm3': config['threshold_mm3'], 'offsets_mm': offsets, 'stop_at_hit': case == 'vise',
                'candidate_direction': model_dir, 'prior_instances': sorted(placed),
                'subset_of_nominal_priors': len(placed) != len(tracked - moving)}, None
    return None, 'No candidate step moves the registered interface occurrence.'


def geometry(case, path, output, time_limit):
    output.mkdir()
    dump(output / 'path.json', path)
    scope = {key: path[key] for key in ('moving', 'static', 'axis', 'threshold_mm3', 'offsets_mm', 'stop_at_hit')}
    scope.update(step_sha256=ref(REPO / CASES[case]['step'])['sha256'], occ='7.9.0', solver=ref(HERE / 'geometry_engine.py')['sha256'])
    key = hashlib.sha256(packed(scope).encode()).hexdigest()
    cache = HERE / 'runtime/geometry_cache' / key
    if (cache / 'pointer.json').is_file():
        hit = read(cache / 'pointer.json')
        result = read(REPO / hit['path'])
        if ref(REPO / hit['path']) != hit:
            raise ValueError('Cached geometry report drift')
        result.update(cache_hit=True, cache_source=hit, wall_s=0.0)
    else:
        environment = Path(os.environ['AEI_OCC_ROOT'])
        child_env = {'PATH': os.pathsep.join([str(environment), str(environment / 'Library/bin'), str(environment / 'Scripts'), os.environ['PATH']]),
                     'PYTHONDONTWRITEBYTECODE': '1', 'SYSTEMROOT': os.environ['SYSTEMROOT']}
        started = time.monotonic()
        try:
            process = subprocess.run([str(environment / 'python.exe'), '-B', '-X', 'utf8', str(HERE / 'geometry_engine.py'), case, str(output)],
                                     timeout=max(1, time_limit), env=child_env, capture_output=True, check=False)
            if process.returncode or not (output / 'solver.json').is_file():
                result = {'status': 'Held', 'reason': 'OCC process did not produce a complete result', 'exit_code': process.returncode}
            else:
                result = read(output / 'solver.json')
                if result['status'] in ('Accepted', 'Rejected') and not result['failed_pairs']:
                    cache.mkdir(parents=True, exist_ok=True)
                    dump(cache / 'pointer.json', ref(output / 'solver.json'))
        except subprocess.TimeoutExpired:
            result = {'status': 'Held', 'reason': 'OCC timeout', 'partial_pairs_retained': (output / 'pairs.jsonl').exists()}
        result.update(cache_hit=False, wrapper_wall_s=time.monotonic() - started)
    result.update(scope_sha256=key, step_id=path.get('step_id'), moving=path['moving'], static=path['static'],
                  axis=path['axis'], terminal_pose=path.get('terminal_pose'), threshold_mm3=path['threshold_mm3'])
    dump(output / 'gate.json', result)
    return result


def verify(case, plan, dest, config, remaining):
    assessment = coverage(case, plan)
    report = evidence(plan, dest)
    path, why = path_from_plan(case, plan, config)
    geo = geometry(case, path, dest / 'geometry', min(remaining(), config['occ_wall_s_per_check'])) if path else {'status': 'Held', 'reason': why, 'called': False}
    geo['called'] = path is not None
    complete = (assessment['covered'] == assessment['denominator'] and not assessment['duplicate'] and not assessment['unregistered']
                and not assessment['dangling_edges'] and not assessment['duplicate_step_id'] and assessment['hard_acyclic'])
    disposition = 'Rejected' if geo['status'] == 'Rejected' else 'Accepted' if report['valid'] and geo['status'] == 'Accepted' and complete else 'Held'
    return {'status': disposition, 'scope': 'registered discrete interface and case-specific structural scope',
            'coverage': assessment, 'evidence_gate': {'valid': report['valid'], 'wall_s': report['wall_s'],
            'issues': [{key: row[key] for key in ('target', 'reason', 'severity') if key in row} for row in report['issues']]},
            'geometry_gate': geo}
