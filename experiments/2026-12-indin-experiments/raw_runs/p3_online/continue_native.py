"""Finish a native attempt at its schema boundary using its own prior tool observations."""

import argparse
import json
import os
from pathlib import Path
import sys
import time

from jsonschema import Draft202012Validator
from common import CASES, HERE, dump, read
from provider import Provider, payload_text
from run import COMPACT, evidence_check, geometry_admission, geometry_check, parse


def compact_context(folder, schema):
    native = read(folder / 'transcript.json')
    observations = []
    for message in native:
        data = message.get('data', {})
        if message.get('type') == 'tool' and data.get('name') == 'task':
            observations.append(str(data.get('content') or '')[:3500])
    definitions = schema['$defs']
    fields = {name: definitions[name]['required'] for name in ('AssemblyStep', 'ConstraintNode', 'ConstraintEdge', 'EvidenceReference')}
    enums = {name: definitions[name]['properties'][field]['enum'] for name, field in
             (('AssemblyStep', 'process_primitive'), ('ConstraintEdge', 'dependency_type'), ('EvidenceReference', 'evidence_level'))}
    case_input = read(folder / 'input.json')
    return (payload_text({key: value for key, value in case_input.items() if key != 'input_files'})
            + '\nCompleted project-native task observations:\n' + '\n'.join(observations)
            + '\nRoot required fields:\n' + payload_text(schema['required'])
            + '\nSchema object required fields and enum values:\n' + payload_text({'required': fields, 'enums': enums}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=CASES)
    parser.add_argument('arm', choices=('step_only', 'full'))
    parser.add_argument('round', type=int)
    args = parser.parse_args()
    folder = HERE / 'runs' / f'{args.case}-{args.arm}-{args.round:02d}'
    previous = folder / 'schema_continuation.json'
    compact = previous.exists() and read(previous).get('error_type') == 'JSONDecodeError'
    suffix = '_retry' if compact else ''
    status_path = folder / f'schema_continuation{suffix}.json'
    prior_http = folder / 'http'
    count = len(list(prior_http.glob('*.json')))
    start = time.perf_counter()
    state = {'status': 'Started', 'preceding_model_requests': count, 'parent_status': read(folder / 'run.json')['status']}
    if status_path.exists() or count >= 22 or (folder / 'plan.json').exists():
        return 1
    provider = None
    try:
        schema = read(HERE / 'assembly_plan.schema.json')
        if compact:
            prompt = ('Return a complete minimal JSON assembly plan, no commentary, with a target of 5,000 English characters. '
                      'Each operation, rationale and summary must be a brief phrase. Group repeated equivalent pieces. '
                      'Use schema_version=step-to-process/assembly-plan/v1 and the input project_id. '
                      'Use only the supplied observations and keep unknowns. ' + COMPACT + '\n' + compact_context(folder, schema))
        else:
            prior = (folder / 'finalization_prompt.txt').read_text(encoding='utf-8')
            prompt = (prior + '\n\nGenerate a new complete plan in the exact schema below. Required keys and enum values '
                      'must match it. The previous candidate at the schema boundary is not reference evidence. '
                      + COMPACT + '\n\nEXACT JSON SCHEMA:\n' + payload_text(schema))
        (folder / f'schema_continuation_prompt{suffix}.txt').write_text(prompt, encoding='utf-8')
        provider = Provider(prior_http)
        provider.count = count
        answer = provider.call('schema-continuation' + suffix, [{'role': 'user', 'content': prompt}], retries=22 - count)
        raw = answer['content']
        (folder / f'schema_continuation_reply{suffix}.txt').write_text(raw, encoding='utf-8')
        candidate, normalized = parse(raw)
        dump(folder / f'candidate_schema_continuation{suffix}.json', candidate)
        errors = list(Draft202012Validator(schema).iter_errors(candidate))
        state.update(normalization=normalized, schema_error_count=len(errors), schema_errors=[
            {'location': list(error.absolute_path), 'rule': error.validator} for error in errors[:100]])
        if errors or candidate.get('project_id') != CASES[args.case]['project_id']:
            state['status'] = 'InvalidCandidate'
        else:
            state['status'] = 'CandidateSchemaValid'
            geo = geometry_check(args.case, candidate, read(folder / 'input.json'), folder) if args.arm == 'full' else {'status': 'DisabledByMethod'}
            state['geogate'] = geo
            annotated = geometry_admission(args.case, candidate, geo, folder)
            gate = evidence_check(annotated, folder)
            state['evidencegate_postcheck'] = gate
            if geo['status'] in {'Rejected', 'NeedsReview'}:
                state['disposition'] = 'GeoGateHold'
            elif not gate['valid']:
                state['disposition'] = 'EvidenceGateHold'
            else:
                final = read(folder / 'gate_plan.json')
                if list(Draft202012Validator(schema).iter_errors(final)):
                    state['disposition'] = 'PostGateSchemaReview'
                else:
                    state['disposition'] = 'CandidateRetained'
                    dump(folder / 'plan.json', final)
    except Exception as exc:
        state.update(status='ExecutionFailure', error_type=type(exc).__name__)
    finally:
        if provider:
            provider.close()
        state['wall_s'] = time.perf_counter() - start
        dump(status_path, state)
        print(args.case, args.arm, 'schema continuation', state['status'], flush=True)
    return int(state['status'] != 'CandidateSchemaValid')


if __name__ == '__main__':
    with open(os.devnull, 'w', encoding='utf-8') as quiet:
        sys.stderr = quiet
        sys.exit(main())
