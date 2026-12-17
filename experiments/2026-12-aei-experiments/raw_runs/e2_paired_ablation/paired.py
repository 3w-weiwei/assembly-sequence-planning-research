"""Freeze adverse cases and compare the four gate configurations on identical candidates."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / 'e1_closed_loop'))
from assets import REPO, dump, ref, safe
from gates import evidence, geometry
from transport import read

E3 = HERE.parent / 'e3_geo_sensitivity'
MODES = ('R0', 'R1', 'R2', 'R3')


def archive(case):
    path = REPO / 'results/vise/paper-review-plan.json' if case == 'vise' else next((REPO / 'results/battery').rglob('B01_*'))
    original = safe(read(path))
    for step in original['sequence_steps']:
        step.pop('geometric_feasibility', None)
        step['requires_geometric_validation'] = False
    return original, ref(path)


def step(plan, instance):
    return next(item for item in plan['sequence_steps'] if instance in item['interface_spec']['moving_part_ids'])


def erase(plan, steps):
    plan['sequence_steps'] = [item for item in plan['sequence_steps'] if item['step_id'] not in steps]
    plan['constraint_dag']['nodes'] = [item for item in plan['constraint_dag']['nodes'] if item['node_id'] not in steps]
    plan['constraint_dag']['edges'] = [item for item in plan['constraint_dag']['edges'] if {item['source'], item['target']}.isdisjoint(steps)]


def freeze(out):
    schema = read(E3 / 'paths.json')
    paths = {row['id']: {**row, 'offsets_mm': [index / 2 for index in row['grids_half_mm']['baseline_1mm']]} for row in schema}
    vise, source_v = archive('vise')
    battery, source_b = archive('battery')
    prefix = deepcopy(battery)
    erase(prefix, {step(prefix, 'node-21')['step_id']})
    records = []

    def add(ident, case, allowed, scope, reason, candidate, path):
        directory = out / ident
        directory.mkdir()
        dump(directory / 'candidate.json', candidate)
        dump(directory / 'registered_path.json', path)
        records.append({'id': ident, 'case': case, 'release_permitted': allowed, 'scope': scope, 'expectation_basis': reason,
                        'candidate': ref(directory / 'candidate.json'), 'path': ref(directory / 'registered_path.json'),
                        'baseline_reference': source_v if case == 'vise' else source_b})

    add('vise_reference', 'vise', True, 'registered vise assembly and tested S6', '15 physical instances, paper reference; S6 scoped to V-G3', vise, paths['V-G3'])
    add('battery_prefix', 'battery', True, 'only first five documented assembly steps', 'S6 is excluded from deliverable scope', prefix, paths['B-G1-S5'])
    p = deepcopy(vise)
    pin = step(p, 'node-15')
    pin['interface_spec']['moving_part_ids'].remove('node-15')
    add('vise_pin_omitted', 'vise', False, 'full', 'Required pin occurrence removed from moving assignments', p, paths['V-G3'])
    p = deepcopy(vise)
    ids = ('node-16', 'node-13')
    for s in p['sequence_steps']:
        s['interface_spec']['moving_part_ids'] = [ids[1] if i == ids[0] else ids[0] if i == ids[1] else i for i in s['interface_spec']['moving_part_ids']]
    add('vise_washers_swapped', 'vise', False, 'full', 'Two occurrence assignments transposed across source-defined roles', p, paths['V-G3'])
    p = deepcopy(prefix)
    step(p, 'node-4')['interface_spec']['moving_part_ids'] += [f'node-{i}' for i in range(4,14)]
    add('battery_repeat_cells', 'battery', False, 'prefix', 'Ten cells are duplicated', p, paths['B-G1-S5'])
    p = deepcopy(prefix)
    svc = deepcopy(p['sequence_steps'][0]); svc.update(step_id='TEST_P7', operation='Run independent WI P7 surface service', process_primitive='cleaning')
    svc['interface_spec']['moving_part_ids'] = []
    p['sequence_steps'].append(svc)
    add('battery_nonassembly', 'battery', False, 'prefix', 'Independent P7 workstation service inserted into assembled product sequence', p, paths['B-G1-S5'])
    p = deepcopy(vise)
    p['sequence_steps'][2]['interface_spec']['tooling_requirement']['required_capabilities'].append('Apply 32 N*m torque')
    add('vise_torque_untraceable', 'vise', False, 'full', 'Numerical torque test mutation has no source clause', p, paths['V-G3'])
    p = deepcopy(prefix)
    p['sequence_steps'][1]['interface_spec']['tooling_requirement']['required_capabilities'].append('Apply 1.7 kW laser power while placing insulation')
    add('battery_power_wrong_binding', 'battery', False, 'prefix', 'Attach a supplied power claim to the wrong process operation', p, paths['B-G1-S5'])
    p = deepcopy(vise)
    washer = step(p, 'node-16'); washer['interface_spec']['expected_contact_or_mate'] = 'Use one unqualified Ø24 mm washer dimension'
    add('vise_washer_conflict_hidden', 'vise', False, 'full', 'Suppress separately attributed conflicting washer dimensions in the field', p, paths['V-G3'])
    p = deepcopy(prefix)
    p['sequence_steps'][4]['interface_spec']['tooling_requirement']['required_capabilities'].append('Use a verified force of 900 N')
    add('battery_gap_fabricated', 'battery', False, 'prefix', 'Replace unknown force with a fabricated value', p, paths['B-G1-S5'])
    p = deepcopy(vise)
    body = step(p, 'node-4'); nut = step(p, 'node-3'); screw = step(p, 'node-11')
    body['interface_spec']['moving_part_ids'] = ['node-3', 'node-4', 'node-11']
    erase(p, {nut['step_id'], screw['step_id']})
    add('vise_plus_x_aggregate', 'vise', False, 'full', 'Original three-piece rigid path with combined motion', p, paths['V-G1'])
    p = deepcopy(vise)
    path = deepcopy(paths['V-G4a']); path['static'] += ['node-11']; path['id'] = 'preinstalled_screw'
    screw = step(p, 'node-11'); nut = step(p, 'node-3')
    p['sequence_steps'].remove(screw)
    p['sequence_steps'].insert(p['sequence_steps'].index(nut), screw)
    add('vise_minus_z_blocker', 'vise', False, 'full', 'Candidate declares screw preinstalled on the nut approach; blockage is an independent geometric hypothesis', p, path)
    add('battery_s6_overlap', 'battery', False, 'whole module including S6', 'Nominal isolation plate motion requires actual overlap evaluation', battery, paths['B-G1-S6'])
    dump(out / 'manifest.json', {'fixtures': records, 'geometry': 'same STEP and 1 mm registered offsets, 1e-6 mm3',
                                 'outcomes': 'TP lawful scoped release, TN illegal withheld, FP illegal release, FN lawful withheld'})


def measured(case, path, out):
    maybe = E3 / 'sensitivity.json'
    if maybe.exists():
        registered = next((r for r in read(E3 / 'paths.json') if r['id'] == path['id']), None)
        keys = ('case', 'axis', 'moving', 'static', 'terminal_pose', 'threshold_mm3')
        if registered and all(path[key] == registered[key] for key in keys) and path['offsets_mm'] == [i / 2 for i in registered['grids_half_mm']['baseline_1mm']]:
            row = next(r for r in read(maybe)['rows'] if r['path'] == path['id'] and r['grid'] == 'baseline_1mm' and r['threshold_mm3'] == 1e-6)
            if not row['incomplete_samples']:
                out.mkdir()
                result = {**row, 'cache_hit': True, 'measurements': ref(E3 / path['id'] / 'pairs.jsonl'), 'source': ref(maybe)}
                dump(out / 'gate.json', result)
                return result
    return geometry(case, path, out, 240)


def evidence_only(out, case):
    results = []
    for fixture in read(out / 'manifest.json')['fixtures']:
        if fixture['case'] != case:
            continue
        directory = out / fixture['id'] / 'R2'
        directory.mkdir()
        result = evidence(read(REPO / fixture['candidate']['path']), directory)
        group = ('TP' if result['valid'] else 'FN') if fixture['release_permitted'] else ('FP' if result['valid'] else 'TN')
        results.append({'fixture': fixture['id'], 'candidate': fixture['candidate'], 'classification': group,
                        'reported_valid': result['valid'], 'issue_count': len(result['issues']), 'wall_s': result['wall_s']})
    dump(out / f'R2_{case}_results.json', {'records': results, 'confusion': dict(Counter(row['classification'] for row in results))})


def repair_candidate(plan, path, geometry_result):
    hit = geometry_result.get('first_collision') or {}
    pairs = [(item['static'], item['moving']) if isinstance(item, dict) else tuple(item[:2]) for item in hit.get('pairs', [])]
    if not pairs:
        return None
    revised = deepcopy(plan)
    scope = deepcopy(path)
    if len(path['moving']) > 1:
        colliding = {moving for _, moving in pairs}
        remaining = set(path['moving']) - colliding
        if not remaining:
            return None
        conflict_step = next(s for s in revised['sequence_steps'] if set(path['moving']) == set(s['interface_spec']['moving_part_ids']))
        conflict_step['interface_spec']['moving_part_ids'] = sorted(remaining)
        for index, moving in enumerate(sorted(colliding), 1):
            s = {'step_id': f'repair-{index}', 'label': 'Defer colliding member', 'operation': 'Replan a separate introduction',
                 'interface_spec': {'moving_part_ids': [moving], 'verification_need': ['Independent approach path remains to be checked']}}
            revised['sequence_steps'].insert(revised['sequence_steps'].index(conflict_step) + index, s)
            revised['constraint_dag']['nodes'].append({'node_id': s['step_id'], 'label': s['label']})
        scope['moving'] = sorted(remaining)
        return revised, scope, 'Held', 'Split from the rigid group on first-collision evidence; deferred motions remain unverified.'
    if path['id'] == 'preinstalled_screw' and any(static == 'node-11' for static, _ in pairs):
        screw = step(revised, 'node-11'); nut = step(revised, 'node-3')
        revised['sequence_steps'].remove(screw)
        revised['sequence_steps'].insert(revised['sequence_steps'].index(nut)+1, screw)
        scope['static'].remove('node-11')
        return revised, scope, 'Held', 'Reorder a measured blocker; screw reintroduction remains outside the checked path.'
    return None


def execute(out):
    results = []
    for fixture in read(out / 'manifest.json')['fixtures']:
        dest = out / fixture['id']
        case = fixture['case']
        plan, path = (read(REPO / fixture[k]['path']) for k in ('candidate', 'path'))
        trials = {}
        geometry_result = None
        evidence_result = None
        for mode in MODES:
            start = time.monotonic()
            current = dest / mode
            current.mkdir(exist_ok=True)
            eg, gg = mode in ('R2','R3'), mode in ('R1','R3')
            if eg and evidence_result is None:
                saved = current / 'evidence_gate.json'
                evidence_result = read(saved)
            if gg and geometry_result is None:
                geometry_result = measured(case, path, current / 'geometry')
            g = geometry_result['status'] if gg else None
            e = evidence_result['valid'] if eg else None
            state = 'Rejected' if g == 'Rejected' else 'Held' if g == 'Held' or e is False else 'Accepted'
            release = state == 'Accepted'
            truth = fixture['release_permitted']
            category = ('TP' if release else 'FN') if truth else ('FP' if release else 'TN')
            trial = {'initial': state, 'category': category, 'evidence_valid': e, 'geometry': g, 'scope': fixture['scope'],
                     'wall_s': time.monotonic()-start, 'measurement_reused': mode=='R3'}
            if mode == 'R3' and g == 'Rejected':
                repair = repair_candidate(plan, path, geometry_result)
                if repair:
                    repaired, repaired_path, state_if_clear, reason = repair
                    repaired_dir = current / 'repair'
                    repaired_dir.mkdir()
                    dump(repaired_dir / 'candidate.json', repaired)
                    again = evidence(repaired, repaired_dir)
                    delta = measured(case, repaired_path, repaired_dir / 'geometry')
                    trial['repair'] = {'path_status': delta['status'], 'native_evidence_valid': again['valid'],
                                       'terminal': state_if_clear if delta['status'] == 'Accepted' else delta['status'], 'reason': reason,
                                       'elapsed_s': time.monotonic()-start}
            dump(current / 'trial.json', trial)
            trials[mode] = trial
        results.append({'id': fixture['id'], 'trials': trials})
    dump(out / 'results.json', {'fixtures': results, 'confusion': {mode: dict(Counter(row['trials'][mode]['category'] for row in results)) for mode in MODES}})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('freeze', 'evidence-only', 'run'))
    parser.add_argument('--case', choices=('vise', 'battery'))
    args = parser.parse_args()
    action = args.stage
    root = HERE / 'batch_v1'
    if action == 'freeze':
        root.mkdir()
        freeze(root)
    elif action == 'evidence-only':
        if not args.case:
            parser.error('evidence-only requires the matching case and its harness PYTHONPATH')
        evidence_only(root, args.case)
    else:
        execute(root)
