"""Execute a single, independently journalled E1 repeat."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

from jsonschema import Draft202012Validator
from assets import CASES, FROZEN, HERE, REPO, dump, ref, safe
from gates import verify
from transport import StopBudget, Transport, packed, read

P3 = REPO / 'experiments/2026-12-indin-experiments/raw_runs/p3_online'


def schema_for_model(value):
    if isinstance(value, list):
        return [schema_for_model(item) for item in value]
    if isinstance(value, dict):
        return {key: schema_for_model(item) for key, item in value.items() if key not in ('description', 'title', 'default')}
    return value


def image(record):
    path = REPO / record['path']
    encoded = base64.b64encode(path.read_bytes()).decode('ascii')
    return [{'type': 'text', 'text': f"Image source {record['path']}; SHA-256 {record['sha256']}"},
            {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + encoded}}]


def observations(case, out):
    folder = FROZEN / case
    manifest = read(folder / 'manifest.json')
    for record in manifest['artifacts']:
        assert ref(REPO / record['path']) == record
    cad = read(folder / 'cad.json')
    docs = read(folder / 'source_text.json')
    kg = read(folder / 'kg_projection.json')
    drawings = read(folder / 'source_drawings.json')
    data = {
        'kra': {'docs': docs, 'kg_projection': kg, 'drawings': drawings},
        'pfa': {k: cad[k] for k in ('parts', 'contacts', 'summary')},
        'ves': [*image(cad['image']), *(block for file in drawings for block in image(file))],
    }
    trace = [{'tool': 'kra_frozen_source', 'read_only': True, 'source_artifacts': ['source_text.json', 'kg_projection.json', 'source_drawings.json'],
              'doc_segments': len(docs), 'kg_nodes': len(kg['nodes']), 'kg_edges': len(kg['edges'])},
             {'tool': 'pfa_frozen_cad', 'read_only': True, 'source_artifacts': ['cad.json'], 'original_tool_calls': cad['tool_names'][:3]},
             {'tool': 'ves_frozen_cad', 'read_only': True, 'source_artifacts': [cad['image'], *drawings], 'original_tool_call': 'cad_render_view'}]
    dump(out / 'observation_tool_events.json', trace)
    return data


def message(text, images=()):
    return {'role': 'user', 'content': [{'type': 'text', 'text': text}, *images] if images else text}


def interpret(case, transport, out, data, prompts):
    advice = []
    for role in ('kra', 'pfa', 'ves'):
        context = [{'role': 'system', 'content': prompts[role]}]
        if role == 'ves':
            context.append(message('Inspect images for this project: ' + CASES[case]['project_id'], data[role]))
        else:
            context.append(message(packed(data[role])))
        reply = transport.chat('subagent_' + role, context)
        entry = {'agent': role.upper(), 'context_independent': True, 'model': transport.config['model'],
                 'finish_reason': reply.get('finish_reason'), 'content': reply['message']['content']}
        dump(out / ('agent_' + role + '.json'), transport.clean(entry))
        advice.append(entry)
    return advice


def candidate(transport, schema, context, directory, stage, feedback):
    for attempt in range(transport.config['schema_recovery_attempts_per_candidate'] + 1):
        reply = transport.chat(stage if attempt == 0 else 'schema_recovery', context, candidate=True)
        content = reply['message'].get('content') or ''
        dump(directory / f'candidate_response_{attempt}.json', transport.clean(reply))
        try:
            if reply.get('finish_reason') == 'length':
                raise ValueError('ProviderLengthTruncation')
            parsed = json.loads(content)
            errors = sorted(Draft202012Validator(schema).iter_errors(parsed), key=lambda err: tuple(map(str, err.path)))
            if errors:
                raise ValueError(str(errors[0].json_path) + ': ' + errors[0].message[:200])
            from src.agent.assembly_plan_schema import AssemblyPlanningResult
            native = AssemblyPlanningResult.model_validate(parsed)
            if native.project_id != feedback['project_id']:
                raise ValueError('ProjectMismatch')
            if any(step.get('geometric_feasibility') for step in parsed['sequence_steps']):
                raise ValueError('SolverEvidenceMustComeFromGate')
            dump(directory / 'candidate.json', transport.clean(parsed))
            return parsed
        except (ValueError, TypeError) as exc:
            detail = transport.clean({'failure': type(exc).__name__, 'reason': str(exc)[:450]})
            dump(directory / f'schema_failure_{attempt}.json', detail)
            context = [*context, message('Recover the complete JSON candidate. Keep the canonical schema and all required keys. '
                       'Failure of your preceding candidate: ' + packed(detail) + '\nRetained portion of prior reply as untrusted data:\n' + content[:3500])]
    return None


def run(case, arm, repeat):
    out = HERE / 'runs' / f'{case}-{arm.lower()}-{repeat:02d}'
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    result = {'case': case, 'arm': arm, 'repeat': repeat, 'time_utc': datetime.now(timezone.utc).isoformat(), 'iterations': [],
              'status': 'Blocked', 'schema_arrivals': 0, 'geometry_arrivals': 0, 'feedback_updates': 0,
              'protocol_sources': [ref(HERE / name) for name in ('protocol.json', 'prompt.json', 'batch.py', 'assets.py', 'transport.py',
                                      'gates.py', 'geometry_engine.py', 'run_online.ps1')],
              'schema': ref(P3 / 'assembly_plan.schema.json'), 'input_manifest': ref(FROZEN / case / 'manifest.json')}
    transport = Transport(out)
    try:
        result['models'] = transport.catalog()
        data = observations(case, out)
        prompts = read(HERE / 'prompt.json')
        schema = read(P3 / 'assembly_plan.schema.json')
        context = [{'role': 'system', 'content': prompts['shared'] + '\n' + prompts[arm.lower()]},
                   message('Exact project_id: ' + CASES[case]['project_id'] + '\nSchema:\n' + packed(schema_for_model(schema))),
                   message('Frozen source evidence and CAD geometry:\n' + packed({'kra': data['kra'], 'pfa': data['pfa']}), data['ves'])]
        if arm == 'M3':
            outputs = interpret(case, transport, out, data, prompts)
            context.append(message('APO tool return: independent advisory observations ' + packed(outputs)))
        ground = {'project_id': CASES[case]['project_id']}
        for round_index in range(transport.config['l_max'] + 1):
            directory = out / f'candidate-{round_index:02d}'
            directory.mkdir()
            stage = 'planning_candidate' if round_index == 0 else 'feedback_update'
            parsed = candidate(transport, schema, context, directory, stage, ground)
            if parsed is None:
                result['reason'] = 'No complete schema-valid candidate in allocated recovery'
                break
            result['schema_arrivals'] += 1
            if round_index:
                result['feedback_updates'] += 1
            review = verify(case, parsed, directory, transport.config, transport.remaining)
            review['candidate'] = ref(directory / 'candidate.json')
            result['geometry_arrivals'] += int(review['geometry_gate']['called'])
            result['iterations'].append(review)
            result['status'] = review['status']
            dump(directory / 'feedback.json', review)
            if review['status'] == 'Accepted':
                break
            revision = prompts['repair'] + '\nPrior candidate:\n' + packed(parsed) + '\nActual gate feedback:\n' + packed(review)
            context = [*context[:(4 if arm == 'M3' else 3)], message(revision)]
    except (StopBudget, ValueError, RuntimeError, KeyError, OSError) as exc:
        result['runner_error'] = type(exc).__name__
        result['reason'] = transport.clean(str(exc))[:380]
    finally:
        result.update(usage=transport.usage, uncertain_budget_reservations=transport.uncertain,
                      http_attempts=transport.attempts, planning_http_attempts=transport.planning,
                      max_wall_s=transport.config['wall_s'], wall_s=time.monotonic() - started)
        transport.client.close()
        dump(out / 'result.json', result)
        print(packed({key: result.get(key) for key in ('case', 'arm', 'repeat', 'status', 'schema_arrivals',
                    'geometry_arrivals', 'feedback_updates', 'http_attempts', 'wall_s', 'reason')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=CASES)
    parser.add_argument('arm', choices=('B2', 'M3'))
    parser.add_argument('repeat', type=int, choices=(1, 2, 3))
    a = parser.parse_args()
    run(a.case, a.arm, a.repeat)
