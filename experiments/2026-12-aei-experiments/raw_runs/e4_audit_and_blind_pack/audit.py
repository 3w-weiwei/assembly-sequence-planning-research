"""Recompute source-only contributions and export 95 field values for blind review."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
P2 = REPO / 'experiments/2026-12-indin-experiments/raw_runs/p2'
sys.path.insert(0, str(P2))
from source_contribution import artifact, contacts, jsonl, load, source, worksheet

ALIASES = ('V12', 'V13', 'V14', 'B13', 'B16', 'B26')
MANUAL_ALIASES = {'V12', 'V13', 'V14', 'B13'}
GEOMETRY_MARKER = re.compile(r'(?i)(?:step_file|\.step\b|CAD几何|cad_geometry|geometry_export|occurrence_mesh)')
ABS = re.compile(r'(?i)[A-Z]:[/\\][^\n";]+')


def sanitized(x):
    if isinstance(x, dict):
        return {key: sanitized(value) for key, value in x.items()}
    if isinstance(x, list):
        return [sanitized(value) for value in x]
    if isinstance(x, str):
        return ABS.sub('<local-source>', x)
    return x


def provenance(alias, line, row):
    sigma = row.get('sigma') or {}
    link = sigma.get('locator')
    kind = sigma.get('source_type')
    if alias == 'B16' or GEOMETRY_MARKER.search(json.dumps(sigma, ensure_ascii=False)):
        decision = 'excluded_step_or_geometry_lineage'
    elif alias in MANUAL_ALIASES and link and kind in ('image', 'document_chunk', 'document'):
        decision = 'document_or_drawing'
    elif alias == 'B26' and kind in ('document_chunk', 'document') and link:
        decision = 'document_structure_auxiliary'
    else:
        decision = 'unresolved_source'
    return sanitized({'alias': alias, 'line': line, 'source_type': kind, 'locator': link, 'decision': decision,
                      'source_id': sigma.get('source_id'), 'predicate': row.get('relation') or row.get('predicate_text')})


def crosswalk(reference, pair_maps):
    records = []
    for case, index in pair_maps.items():
        expected = defaultdict(list)
        for item in reference[case]['F_adjacency']:
            ident = item[0]
            pairs = item[3]
            for pair in pairs:
                expected[tuple(sorted(f'node-{number}' for number in pair))].append(ident)
        for key, candidate in index.items():
            matched = expected[key]
            records.append({'case': case, **candidate, 'reference_ids': matched,
                            'status': 'registered_candidate_match' if matched else 'outside_fixed_reference_unresolved',
                            'reason': ('Pair shares at least one registered source adjacency. Applicable face-level semantics remain heuristic.'
                                       if matched else 'Pair is outside the fixed source enumeration. With the available reference, adjacency and product assembly relevance remain unresolved.')})
    return records


def source_audit():
    fixed = load(P2 / 'reference.json')
    pair_maps = {'vise': contacts('V11')[0], 'battery': contacts('B05')[0]}
    triples = {alias: jsonl(source(alias)) for alias in ALIASES}
    provenance_rows = [provenance(alias, index, triple) for alias, rows in triples.items() for index, triple in rows.items()]
    by_id = {(item['alias'], item['line']): item for item in provenance_rows}
    report = []
    counters = defaultdict(Counter)
    for item in worksheet(fixed, pair_maps, triples):
        record = {key: item[key] for key in ('case', 'category', 'id', 'claim', 'reference', 'qualification')}
        for channel in ('kg_direct', 'kg_traceable_derivation'):
            refs = [by_id[obs['source'], obs['line']] for obs in item[channel]]
            record[channel] = [value for value in refs if value['decision'] == 'document_or_drawing']
            if len(record[channel]) != len(refs):
                record.setdefault('excluded_assertions', []).extend(r for r in refs if r['decision'] != 'document_or_drawing')
        record['step_candidate_pairs'] = [row['endpoint_ids'] for row in item['step_direct']]
        report.append(sanitized(record))
        counter = counters[(item['case'], item['category'])]
        counter.update({'reference_items': 1, 'docKG_direct': int(bool(record['kg_direct'])),
                        'docKG_derived': int(bool(record['kg_traceable_derivation'])),
                        'step_candidate': int(bool(record['step_candidate_pairs']))})
    mapping = crosswalk(fixed, pair_maps)
    assert len(report) == 70 and [len(pair_maps[case]) for case in ('vise', 'battery')] == [33, 46]
    return {'inputs': [artifact(path) for path in (P2 / 'reference.json', source('V11'), source('B05'), *(source(a) for a in ALIASES))],
            'fixed_items': report, 'raw_assertion_lineage': provenance_rows, 'cad_pair_crosswalk': mapping,
            'references_by_case': {case: len(fixed[case]['F_adjacency']) for case in pair_maps},
            'confirmed_non_assembly_pairs': 0,
            'unknown_pair_count': sum(r['status'] == 'outside_fixed_reference_unresolved' for r in mapping),
            'category_counts': [{'case': case, 'category': cat, **count} for (case, cat), count in counters.items()]}


def value_fields(record):
    interface = record['interface_spec']
    return {'prim': record['process_primitive'], 'B_M': {key: interface.get(key) for key in ('base_part_ids', 'moving_part_ids')},
            'F': {key: interface.get(key) for key in ('assembly_surfaces', 'expected_contact_or_mate')},
            'Theta': interface.get('pose_requirement'), 'Gamma': interface.get('tooling_requirement')}


def clean_value(value):
    if isinstance(value, dict):
        return {key: clean_value(item) for key, item in value.items() if key not in
                ('confidence', 'status', 'evidence_ids', 'source_evidence_ids', 'needs_review', 'human_review_required')}
    if isinstance(value, list):
        return [clean_value(item) for item in value]
    return sanitized(value)


def blind_rows():
    rows = []
    records = [('虎钳', REPO / 'results/vise/paper-review-plan.json'), ('电池', source('B01'))]
    for case, archive in records:
        plan = load(archive)
        sources = {row['evidence_id']: row for row in plan['evidence_trace']}
        for index, step in enumerate(plan['sequence_steps']):
            refs = step['interface_spec'].get('field_evidence_ids', {})
            for field, value in value_fields(step).items():
                evidence = []
                for ident in refs.get(field, []):
                    stored = sources.get(ident, {})
                    label = stored.get('source_label') or ''
                    raw = stored.get('source_locator') or ''
                    if any(mark in (label + raw) for mark in ('图', '说明书', '工艺', 'WI', 'STEP', 'BOM')) and 'interference_report' not in raw:
                        leaf = re.split(r'[/\\]', raw)[-1] if raw else ''
                        evidence.append(' / '.join(value for value in (label, leaf) if value))
                if case == '电池' and index < 6:
                    wi = [4, 5, 5, 6, 9, 10][index]
                    evidence.append(f'data/raw/battery/作业指导书/作业指导书.html#table/tbody/tr[{wi}]；工序来源，单字段支持待审')
                components = [*step['interface_spec'].get('base_part_ids', []), *step['interface_spec'].get('moving_part_ids', [])]
                if field in ('B_M', 'F') and components:
                    original = 'data/raw/vise/虎钳装配体_complete.STEP' if case == '虎钳' else 'data/raw/battery/zongzhuang.STEP'
                    evidence.append(original + '#occurrence-ids=' + ','.join(dict.fromkeys(components)))
                rows.append({'序号': str(len(rows) + 1).zfill(3), '产品': case, '步骤': step['step_id'], '字段': field,
                             '字段原值': json.dumps(clean_value(value), ensure_ascii=False, separators=(',', ':')),
                             '出处位置': '；'.join(dict.fromkeys(evidence)) or '缺直接可核出处',
                             '工艺人员甲评分': '', '工艺人员乙评分': ''})
    assert len(rows) == 95 and len({(row['产品'], row['步骤'], row['字段']) for row in rows}) == 95
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    report = HERE / 'provenance_audit.json'
    csv_path = HERE / 'blind_review_95_items.csv'
    data, rows = source_audit(), blind_rows()
    if args.check:
        assert load(report) == data
        with csv_path.open(encoding='utf-8-sig', newline='') as stream:
            assert list(csv.DictReader(stream)) == rows
        return
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with csv_path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
