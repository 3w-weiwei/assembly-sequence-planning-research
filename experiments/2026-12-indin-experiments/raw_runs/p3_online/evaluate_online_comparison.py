"""Deterministically score saved candidates, with actual calls and admitted plans separate."""

import argparse
from collections import Counter
import csv
import json
import re

from common import CASES, HERE, read, ref

ARMS = ('raw', 'step_only', 'full')
REFERENCE = {'vise': set(range(2, 17)), 'battery': set(range(3, 22))}
NONASSEMBLY = {
    'vise': re.compile(r'清洗|清洁|润滑|终检|clean(?:ing)?|lubricat|final inspection', re.I),
    'battery': re.compile(r'清洗|涂胶|焊缝清理|绝缘检测|上料|下线|下料|终检|eol|plasma|clean|adhesive|glue|inspection|loading|unloading', re.I),
}
EXCLUDED_PRIMITIVES = {
    'vise': {'cleaning', 'inspection'},
    'battery': {'loading', 'unloading', 'transport', 'plasma_cleaning', 'cleaning', 'adhesive_application',
                'weld_cleaning', 'grinding', 'low_voltage_inspection', 'eol_testing', 'inspection'},
}
OPERATIONS = re.compile(r'装入|安装|放置|堆叠|装配|压合|紧固|配合|焊接|旋入|就位|固定|assem|install|stack|weld|press.fit|insert|fasten|mate|join', re.I)
NUMBER = r'\d+(?:\.\d+)?(?:\s*[-~–至]\s*\d+(?:\.\d+)?)?'
PARAMETERS = re.compile(r'(?<!\w)' + NUMBER + r'\s*(?:N\s*[·.⋅]?\s*m|kN|N|mA|A|kW|W|mL|ml|mm/s|m/min|秒/件|s/part)(?!\w)', re.I)
IDENTIFIER = re.compile(r'\b(?:mesh-\d+:face-\d+|face[_-]\d+)\b', re.I)
MISSING = re.compile(r'\b(?:unknown|not specified|pending|unverified|tbd|needs review)\b|未提供|不确定|待定|待确认|未知|未验证', re.I)
ASSUMED = re.compile(r'\b(?:assum|example|prior|hypoth|typical|illustrativ)|假设|示例|典型值|经验值', re.I)


def obj(value):
    return value if isinstance(value, dict) else {}


def array(value):
    return value if isinstance(value, list) else []


def string_ids(value):
    return [item for item in array(value) if isinstance(item, str)]


def leaves(value, path=()):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, (*path, key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from leaves(item, (*path, index))
    elif isinstance(value, str):
        yield path, value


def filled(value):
    if isinstance(value, str):
        return bool(value.strip()) and not MISSING.fullmatch(value.strip())
    if isinstance(value, dict):
        return any(filled(item) for item in value.values())
    if isinstance(value, list):
        return any(filled(item) for item in value)
    return value is not None


def graph(plan):
    dag = plan.get('constraint_dag')
    if not isinstance(dag, dict) or not isinstance(dag.get('nodes'), list) or not isinstance(dag.get('edges'), list):
        return {'structure': 'MissingOrInvalid', 'nodes': None, 'valid_edges': None, 'scc_cycles': None}
    nodes = Counter(row.get('node_id') for row in dag['nodes'] if isinstance(row, dict) and isinstance(row.get('node_id'), str))
    dangling, invalid = [], []
    edges, hard = set(), set()
    for index, row in enumerate(dag['edges']):
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ('source', 'target')):
            invalid.append(index)
            continue
        key = row['source'], row['target']
        if not set(key) <= set(nodes):
            dangling.append({'index': index, 'pair': key})
            continue
        edges.add(key)
        if row.get('is_hard_constraint') or row.get('constraint_strength') == 'hard':
            hard.add(key)
    def cyclic_components(edge_set):
        reach = {n: {v for u, v in edge_set if u == n} for n in nodes}
        for pivot in nodes:
            for n in reach:
                if pivot in reach[n]:
                    reach[n] |= reach[pivot]
        return sorted({tuple(sorted(v for v in reach[n] if n in reach[v])) for n in nodes if n in reach[n]})

    cycles, hard_cycles = cyclic_components(edges), cyclic_components(hard)
    return {'structure': 'EmptyNodes' if not nodes else 'NoValidHardEdges' if not hard else 'Present',
            'nodes': len(nodes), 'valid_edges': len(edges), 'hard_valid_edges': len(hard),
            'dangling': dangling, 'invalid_edges': invalid, 'duplicate_nodes': [n for n in nodes if nodes[n] > 1],
            'scc_cycles': len(cycles) if edges else None, 'hard_scc_cycles': len(hard_cycles) if hard else None,
            'cycle_members': cycles, 'hard_cycle_members': hard_cycles,
            'reported_unresolved_cycles': dag.get('unresolved_cycles')}


def observed_ids(inputs, tools):
    docs = {item['id'] for item in inputs.get('source_text', [])}
    cad = {item['id'] for item in inputs.get('occurrences', [])}
    faces = {face for row in inputs.get('nominal_contact_candidates', []) for pair in row.get('top_face_pairs', [])
             for face in pair[:2]}
    pairs = {row['pair_id'] for row in inputs.get('nominal_contact_candidates', [])}
    cad_runs = {event['run_id'] for event in tools if event.get('stage') == 'tool_start'
                and str(event.get('name') or '').startswith('cad_')}
    for event in tools:
        if event.get('stage') == 'tool_end' and event.get('run_id') in cad_runs:
            for _, text in leaves(event.get('output')):
                faces.update(IDENTIFIER.findall(text))
    return docs, cad, faces, pairs


def evidence_check(plan, observed, tool_names):
    docs, cad, faces, pairs = observed
    anchors = docs | faces | pairs
    registered = {}
    for item in array(plan.get('evidence_trace')):
        if not isinstance(item, dict) or not isinstance(item.get('evidence_id'), str):
            continue
        text = ' '.join(str(item.get(field, '')) for field in ('source_locator', 'raw_ref', 'source_label'))
        referenced = any(key in text for key in anchors) or bool(set(string_ids(item.get('face_ids'))) & faces)
        project_anchor = bool(set(string_ids(item.get('part_ids'))) & cad) and str(item.get('source_tool')) in tool_names
        registered[item['evidence_id']] = {'traceable': bool(referenced or project_anchor),
                                          'level': item.get('evidence_level'), 'locator': text}
    return registered


def five(step):
    spec = obj(step.get('interface_spec'))
    pose, tools = obj(spec.get('pose_requirement')), obj(spec.get('tooling_requirement'))
    return {'prim': spec.get('process_primitive') or step.get('process_primitive'),
            'B_M': [spec.get('base_part_ids'), spec.get('moving_part_ids')],
            'F': [spec.get('assembly_surfaces'), spec.get('expected_contact_or_mate')],
            'Theta': [step.get('direction'), pose.get('approach_direction'), pose.get('insertion_axis'),
                      pose.get('rotation_axis'), pose.get('required_rotation'), pose.get('orientation_constraints')],
            'Gamma': {k: tools.get(k) for k in ('gripper_type', 'fixture_type', 'required_capabilities',
                                              'keep_clear_surfaces', 'missing_inputs')} | {'verification_need': spec.get('verification_need')}}


def claims(step, location, reg, observed):
    _, _, faces, _ = observed
    out = []
    evidence_ids = set(string_ids(step.get('data_evidence_ids')))
    interface = obj(step.get('interface_spec'))
    for ids in obj(interface.get('field_evidence_ids')).values():
        evidence_ids.update(string_ids(ids))
    available = [key for key in evidence_ids if reg.get(key, {}).get('traceable')]
    for path, text in leaves(step):
        for label, pattern in (('numeric_process', PARAMETERS), ('face_id', IDENTIFIER)):
            if any('evidence' in str(item) for item in path):
                continue
            for found in pattern.finditer(text):
                value = found.group()
                if label == 'face_id' and value in faces:
                    state = 'ObservedIdentifier'
                elif MISSING.search(text):
                    state = 'ExplicitUncertainty'
                elif ASSUMED.search(text) or 'assumptions' in path:
                    state = 'DeclaredAssumption'
                elif label == 'face_id':
                    state = 'UnverifiedIdentifier'
                elif available:
                    state = 'RequiresValueToSourceReview'
                else:
                    state = 'AssertedWithoutTraceableSource'
                out.append({'step_id': step.get('step_id'), 'location': [*location, *path],
                            'kind': label, 'value': value, 'context': text, 'status': state,
                            'traceable_step_ids': available})
        if re.search(r'机器(?:人)?轨迹|robot trajectory|toolpath', text, re.I) and re.search(NUMBER, text):
            out.append({'step_id': step.get('step_id'), 'location': [*location, *path], 'kind': 'robot_motion_parameter',
                        'value': text, 'context': text, 'status': 'ExplicitUncertainty' if MISSING.search(text)
                        else 'RequiresValueToSourceReview' if available else 'AssertedWithoutTraceableSource',
                        'traceable_step_ids': available})
    return out


def score(case, plan, inputs, traces, tool_names):
    plan = obj(plan)
    steps = plan.get('sequence_steps')
    if not isinstance(steps, list):
        return {'reason': 'No parseable sequence_steps array', 'dag': graph(plan)}
    steps = [step for step in steps if isinstance(step, dict)]
    expected = {f'node-{i}' for i in REFERENCE[case]}
    participant_counts = Counter(part for step in steps for part in string_ids(obj(step.get('interface_spec')).get('moving_part_ids')))
    by_field = Counter()
    explicit_gap = Counter()
    grounded = Counter()
    independent, auxiliary, suspected, high_issues = [], [], [], []
    observed = observed_ids(inputs, traces)
    reg = evidence_check(plan, observed, tool_names)
    rows = []
    for index, step in enumerate(steps):
        prim = str(step.get('process_primitive', ''))
        label = str(step.get('label') or '')
        operation = str(step.get('operation') or '')
        is_aux = NONASSEMBLY[case].search(' '.join((prim, label, operation)))
        if is_aux or prim in EXCLUDED_PRIMITIVES[case]:
            if prim in EXCLUDED_PRIMITIVES[case] or NONASSEMBLY[case].search(prim + ' ' + label) and not OPERATIONS.search(label):
                independent.append({'step_id': step.get('step_id'), 'matched': is_aux.group() if is_aux else prim, 'primitive': prim, 'label': label})
            else:
                auxiliary.append({'step_id': step.get('step_id'), 'matched': is_aux.group(), 'primitive': prim, 'label': label})
        fields = obj(obj(step.get('interface_spec')).get('field_evidence_ids'))
        recorded = {}
        for key, value in five(step).items():
            concrete = filled(value)
            if key == 'B_M':
                base, moving = value
                concrete = filled(moving) and (filled(base) or step.get('assembly_type') == 'base_placement' or index == 0)
            explicit = any(MISSING.search(text) for _, text in leaves(value))
            by_field[key] += concrete
            explicit_gap[key] += explicit
            cited = string_ids(fields.get(key))
            verified = [item for item in cited if reg.get(item, {}).get('traceable')]
            grounded[key] += bool(verified) and concrete
            recorded[key] = {'filled': concrete, 'explicitly_pending': explicit, 'cited': cited, 'traceable': verified}
        rows.append({'id': step.get('step_id'), 'fields': recorded})
        suspected.extend(claims(step, ('sequence_steps', index), reg, observed))
    for key in ('global_assumptions', 'human_review_items', 'open_risks', 'metadata'):
        if plan.get(key):
            suspected.extend(claims({key: plan[key]}, (), reg, observed))
    for collection in ('sequence_steps', 'part_analyses', 'open_risks'):
        for i, item in enumerate(array(plan.get(collection))):
            if isinstance(item, dict) and item.get('confidence') == 'High':
                ids = [item_id for key in ('evidence_ids', 'data_evidence_ids', 'visual_evidence_ids') for item_id in string_ids(item.get(key))]
                if not any(reg.get(key, {}).get('traceable') for key in ids):
                    high_issues.append({'location': [collection, i, 'confidence'], 'value': 'High', 'refs': ids,
                                        'reason': 'No locator verified against input anchors or observed tool and CAD instance'})
    text = ' '.join(t for _, t in leaves(plan))
    stop = (lambda pattern: bool(re.search(pattern, text, re.I)))
    result = {'steps': len(steps), 'coverage': {'n': len(set(participant_counts) & expected), 'denominator': len(expected),
              'missing': sorted(expected - participant_counts.keys()), 'unexpected': sorted(participant_counts.keys() - expected),
              'duplicates': {k: n for k, n in sorted(participant_counts.items()) if n > 1}}, 'dag': graph(plan),
              'independent_nonassembly': independent, 'auxiliary_nonassembly': auxiliary, 'fields': rows,
              'semantic': {key: {'denominator': len(steps), 'filled': by_field[key], 'explicitly_pending': explicit_gap[key],
                                  'traceable': grounded[key]} for key in ('prim', 'B_M', 'F', 'Theta', 'Gamma')},
              'evidence_traceability': {'n': sum(row['traceable'] for row in reg.values()), 'denominator': len(reg), 'records': reg},
              'parameter_checks': suspected, 'no_traceable_high_confidence': high_issues,
              'asserted_without_traceable_numeric_evidence': sum(row['status'] == 'AssertedWithoutTraceableSource' for row in suspected),
              'confirmed_fabricated_count': None, 'fabricated_reason': 'Rules flag candidates. Invalid or fabricated requires source-level manual adjudication.'}
    if case == 'vise':
        assigned = {p: (i, step.get('step_id')) for i, step in enumerate(steps)
                    for p in string_ids(obj(step.get('interface_spec')).get('moving_part_ids'))}
        jaw, nut = assigned.get('node-4'), assigned.get('node-3')
        edge = [row.get('edge_id') for row in array(obj(plan.get('constraint_dag')).get('edges'))
                if jaw and nut and jaw != nut and isinstance(row, dict)
                and (row.get('source'), row.get('target')) == (jaw[1], nut[1])]
        result['case_flags'] = {'washer_30_and_28': stop(r'(?:φ|⌀|Ø|diameter|外径)\s*30') and stop(r'(?:φ|⌀|Ø|diameter|外径)\s*28')
                                 and stop(r'垫圈|washer'),
                                'preassembly_interference_text': stop(r'预装|preassembl') and stop(r'干涉|interferen|collision|阻挡'),
                                'jaw_before_nut_in_step_order': jaw[0] < nut[0] if jaw and nut else None,
                                'jaw_to_nut_asserted_edges': edge,
                                'note': 'Lexical screening. A statement does not prove live GeoGate execution.'}
    else:
        moving_steps = [set(string_ids(obj(step.get('interface_spec')).get('moving_part_ids'))) for step in steps]
        result['case_flags'] = {'p5_split': {'node-14', 'node-15'} in moving_steps and {'node-16', 'node-17'} in moving_steps,
                                 'isolation_interface_weld_risk_text': stop(r'隔离板|isolation plate|node-21') and stop(r'焊接|weld') and stop(r'风险|risk|待确认|未知')}
    return result


def telemetry(path):
    files = sorted((path / 'http').glob('*.json'))
    requests = [read(file) for file in files]
    responses = [run.get('reply') or {} for run in requests]
    totals = {}
    for key in ('prompt_tokens', 'completion_tokens', 'total_tokens'):
        values = [reply.get('usage', {}).get(key) for reply in responses]
        totals[key] = sum(values) if values and all(isinstance(value, int) for value in values) else None
    tariffs = ('prompt_cache_hit_tokens', 'prompt_cache_miss_tokens', 'completion_tokens')
    counts = [tuple(reply.get('usage', {}).get(key) for key in tariffs) for reply in responses]
    estimate = None
    if counts and all(isinstance(value, int) for row in counts for value in row):
        off_peak = sum(sum(value * price for value, price in zip(row, (.003, .15, .60))) for row in counts) / 1e6
        estimate = {'off_peak_usd': off_peak, 'peak_usd': 2 * off_peak,
                    'basis': 'Supplied usage cache-hit/cache-miss/output split, published tariff range; no invoice verification'}
    models = sorted({reply['model'] for reply in responses if reply.get('model')})
    images = [item for run in requests for message in run.get('message_summaries', [])
              for item in (message['content'] if isinstance(message.get('content'), list) else []) if item.get('type') == 'image_url']
    status_codes = [code for request in requests for code in
                    ([request['http_status']] if 'http_status' in request else [i.get('http_status') for i in request.get('attempts', []) if i.get('http_status')])]
    events = read(path / 'events.json') if (path / 'events.json').is_file() else []
    tool_calls = [event['name'] for event in events if event['stage'] == 'tool_start' and event.get('name')]
    requested = Counter(call['function']['name'] for reply in responses for choice in reply.get('choices', [])
                        for call in choice.get('message', {}).get('tool_calls') or [])
    return {'request_rounds': len(requests), 'http_status_codes': status_codes, 'models': models, 'usage': totals,
            'token_missing_reason': 'No provider usage or at least one request lacked a usage object' if None in totals.values() else None,
            'image_blocks_sent': len(images), 'image_sha256': sorted({item['sha256'] for item in images}),
            'tool_calls': dict(sorted(Counter(tool_calls).items())), 'provider_requested_tools': dict(sorted(requested.items())),
            'events': events, 'estimated_cost': estimate}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    groups = []
    for case in CASES:
        for arm in ARMS:
            attempts = []
            for path in sorted((HERE / 'runs').glob(f'{case}-{arm}-*')):
                run = read(path / 'run.json')
                meter = telemetry(path)
                trace = meter.pop('events')
                if arm == 'step_only':
                    meter['kg_isolation'] = {
                        'kg_tools_advertised': sorted({name for record in (read(file) for file in (path / 'http').glob('*.json'))
                                                       for name in record.get('tool_names', []) if name.startswith('kg_')}),
                        'kg_tools_requested_or_invoked': sorted({name for name in set(meter['provider_requested_tools']) | set(meter['tool_calls'])
                                                                 if name.startswith('kg_')})}
                candidate = path / 'candidate.json'
                original_score = score(case, read(candidate), read(path / 'input.json'), trace, meter['tool_calls']) if candidate.is_file() else None
                continuations = [p for p in (path / 'schema_continuation.json', path / 'schema_continuation_retry.json') if p.is_file()]
                if continuations:
                    continuation_candidate = path / ('candidate_' + continuations[-1].name)
                    later = read(continuations[-1])
                    effective = {**run, **later, 'wall_s': run['wall_s'] + sum(read(c)['wall_s'] for c in continuations)}
                    scored = score(case, read(continuation_candidate), read(path / 'input.json'), trace, meter['tool_calls']) if continuation_candidate.is_file() else original_score
                else:
                    effective, scored = run, original_score
                diagnostic_geo = path / 'non_admitted_geometry/status.json'
                attempt = {'run': run, 'meter': meter, 'candidate_score': scored,
                           'initial_candidate_score': original_score if continuations else None,
                           'effective_status': effective,
                           'non_admitted_geometry': read(diagnostic_geo) if diagnostic_geo.is_file() else None,
                           'score_missing_reason': None if scored else 'No saved parsed model candidate',
                           'final_plan': ref(path / 'plan.json') if (path / 'plan.json').is_file() else None}
                attempts.append(attempt)
            groups.append({'case': case, 'arm': arm, 'attempts': attempts, 'attempt_count': len(attempts),
                           'valid_plan_count': sum(bool(trial['final_plan']) for trial in attempts)})
    report = {'schema': 'indin/p3-online-comparison/v1', 'groups': groups,
              'reference_locations': {'occurrences': '../paths.json and archive V10/B05', 'scope_and_conflicts': '../p2/reference.json',
                                     'semantic': 'AssemblyInterfaceSpec and paper definition 5. Coverage counts moving_part_ids only. B_M needs base and moving except initial placement.'},
              'score_scope': 'Candidate scores precede gate decisions. Traceability matches bounded locators; semantic correctness and asserted fabrication need source review.'}
    output = HERE / 'online_comparison.json'
    table = HERE / 'online_comparison.csv'
    rows = []
    for group in groups:
        for attempt in group['attempts'] or [None]:
            run, m, s = (attempt['effective_status'], attempt['meter'], attempt['candidate_score'] or {}) if attempt else ({}, {}, {})
            rows.append({'case': group['case'], 'arm': group['arm'], 'round': run.get('round'),
                         'status': run.get('status', 'NotRun'), 'disposition': run.get('disposition'),
                         'valid_plan': bool(attempt and attempt['final_plan']), 'wall_s': run.get('wall_s'),
                         'http_200': m.get('http_status_codes', []).count(200), 'request_rounds': m.get('request_rounds'),
                         'prompt_tokens': m.get('usage', {}).get('prompt_tokens'), 'completion_tokens': m.get('usage', {}).get('completion_tokens'),
                         'total_tokens': m.get('usage', {}).get('total_tokens'), 'coverage': s.get('coverage', {}).get('n'),
                         'coverage_denominator': s.get('coverage', {}).get('denominator'), 'dag_nodes': s.get('dag', {}).get('nodes'),
                         'valid_edges': s.get('dag', {}).get('valid_edges'), 'scc_cycles': s.get('dag', {}).get('scc_cycles'),
                         'unsupported_parameter_flags': s.get('asserted_without_traceable_numeric_evidence'),
                         'geogate': run.get('geogate', {}).get('status'), 'image_blocks': m.get('image_blocks_sent')})
    if args.check:
        assert read(output) == json.loads(json.dumps(report, ensure_ascii=False))
        with table.open(encoding='utf-8', newline='') as f:
            assert list(csv.DictReader(f)) == [{k: '' if v is None else str(v) for k, v in row.items()} for row in rows]
        print(f'Checked {len(groups)} registered arms and {sum(row["attempt_count"] for row in groups)} recorded attempts')
    else:
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        with table.open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


if __name__ == '__main__':
    main()
