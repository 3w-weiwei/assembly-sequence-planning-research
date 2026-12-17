"""Strict wire contract. Only model-emitted decisions and registered citations are mapped."""
import re

VERSION = 'aei-segments/v2'
FIELDS = ('prim', 'B_M', 'F', 'Theta', 'Gamma')
CHUNK = 6
MAX_STEPS = 18


def check(condition, message):
    if not condition:
        raise ValueError(message)


def keys(obj, expected):
    check(isinstance(obj, dict) and set(obj) == set(expected.split()), 'Unexpected or missing fields: ' + expected)


def string(value, limit=240):
    check(isinstance(value, str) and 0 < len(value.strip()) <= limit, 'Invalid string or length')


def refs(value, registry):
    check(isinstance(value, list) and len(value) <= 5 and all(isinstance(r, str) and r in registry for r in value)
          and len(set(value)) == len(value), 'Unknown or repeated registered reference')


def skeleton(value, registry, physical, allowed_relation):
    keys(value, 'version steps edges gaps')
    check(value['version'] == VERSION and isinstance(value['steps'], list) and 0 < len(value['steps']) <= MAX_STEPS, 'Skeleton version or step count')
    seen = set()
    for step in value['steps']:
        keys(step, 'id label moving base')
        check(isinstance(step['id'], str) and re.fullmatch(r'S[1-9][0-9]?', step['id']) and step['id'] not in seen, 'Invalid or duplicate step ID')
        seen.add(step['id'])
        string(step['label'], 120)
        for field in ('moving', 'base'):
            ids = step[field]
            check(isinstance(ids, list) and all(isinstance(x, str) and x in physical for x in ids) and len(ids) == len(set(ids)), 'Illegal physical ID in ' + field)
        check(not set(step['base']) & set(step['moving']), 'Conflicting physical roles within step')
    check(isinstance(value['edges'], list) and len(value['edges']) <= 45, 'Edge count')
    pairs = set()
    for edge in value['edges']:
        keys(edge, 'a b strength relation rule why refs')
        pair = (edge['a'], edge['b'])
        check(all(isinstance(id_, str) and id_ in seen for id_ in pair) and pair[0] != pair[1] and pair not in pairs, 'Invalid/duplicate edge')
        pairs.add(pair)
        check(edge['strength'] in ('hard', 'soft') and edge['relation'] in allowed_relation, 'Edge classification')
        check(edge['rule'] is None or isinstance(edge['rule'], str) and len(edge['rule']) <= 80, 'Edge rule')
        string(edge['why'])
        refs(edge['refs'], registry)
    check(isinstance(value['gaps'], list) and len(value['gaps']) <= 30, 'Gap count')
    for gap in value['gaps']:
        keys(gap, 'target reason')
        check(gap['target'] in seen or gap['target'] == 'plan', 'Invalid gap target')
        string(gap['reason'])
    return value


def segment(value, ids, registry, primitives):
    keys(value, 'version rows')
    check(value['version'] == VERSION and isinstance(value['rows'], list), 'Segment envelope')
    check([row.get('id') for row in value['rows']] == ids, 'Missing, duplicate, reordered or extra segment steps')
    for row in value['rows']:
        keys(row, 'id prim operation mate direction pose gamma refs')
        check(row['prim'] in primitives, 'Unsupported process primitive')
        string(row['operation'])
        for field in ('mate', 'pose', 'gamma'):
            if row[field] is not None:
                string(row[field])
        vector = row['direction']
        check(vector is None or isinstance(vector, list) and len(vector) == 3 and
              all(type(n) in (int, float) and -1 <= n <= 1 for n in vector) and any(vector), 'Invalid direction vector')
        keys(row['refs'], ' '.join(FIELDS))
        for references in row['refs'].values():
            refs(references, registry)
    return value


def assemble(project, tree, fragments, registry):
    steps = tree['steps']
    attrs = [row for fragment in fragments for row in fragment['rows']]
    check([s['id'] for s in steps] == [row['id'] for row in attrs], 'Segment coverage or ordering mismatch')
    used = set()
    result = []
    for s, a in zip(steps, attrs):
        cited = sorted({ref for group in a['refs'].values() for ref in group})
        used.update(cited)
        spec = {'process_primitive': a['prim'], 'base_part_ids': s['base'], 'moving_part_ids': s['moving'],
                'expected_contact_or_mate': a['mate'], 'field_evidence_ids': a['refs'], 'evidence_ids': cited,
                'pose_requirement': {'approach_direction': a['direction'], 'orientation_constraints': [a['pose']] if a['pose'] else []},
                'tooling_requirement': {'required_capabilities': [a['gamma']] if a['gamma'] else []}}
        result.append({'step_id': s['id'], 'label': s['label'], 'operation': a['operation'],
                       'process_primitive': a['prim'], 'interface_spec': spec})
    edges = []
    for i, edge in enumerate(tree['edges'], 1):
        edges.append({'edge_id': f'E{i}', 'source': edge['a'], 'target': edge['b'], 'dependency_type': edge['relation'],
                      'constraint_strength': edge['strength'], 'is_hard_constraint': edge['strength'] == 'hard',
                      'source_rule': edge['rule'], 'rationale': edge['why'], 'evidence_ids': edge['refs']})
        used.update(edge['refs'])
    return {'schema_version': 'step-to-process/assembly-plan/v1', 'project_id': project,
            'part_analyses': [{'part_id': part} for part in sorted({p for s in steps for p in s['moving'] + s['base']})],
            'sequence_steps': result, 'constraint_dag': {'nodes': [{'node_id': s['id'], 'label': s['label']} for s in steps], 'edges': edges},
            'evidence_trace': [registry[ref] for ref in sorted(used)],
            'knowledge_gaps': [{'gap_id': f'G{i}', **gap} for i, gap in enumerate(tree['gaps'], 1)]}
