"""Serial planning with a compact skeleton and bounded attribute fragments."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from assets import CASES, FROZEN, REPO, dump, ref
from batch import P3, interpret, message, observations
from gates import evidence, verify
from transport import StopBudget, Transport, packed, read
from contract import CHUNK, VERSION, assemble, check, segment, skeleton
from jsonschema import Draft202012Validator

PROGRAM = read(HERE / 'protocol.json')
SCHEMA = read(P3 / 'assembly_plan.schema.json')
PRIM = SCHEMA['$defs']['AssemblyStep']['properties']['process_primitive']['enum']
REL = SCHEMA['$defs']['ConstraintEdge']['properties']['dependency_type']['enum']


def registry_row(ident, level, source, locator, artifact=None):
    return {'evidence_id': ident, 'source_tool': source, 'evidence_level': level, 'summary': locator,
            'source_locator': locator, **({'artifact_path': artifact} if artifact else {})}


def register(case, data):
    cad = read(FROZEN / case / 'cad.json')
    physical = {p['id']: p['name'] for p in cad['parts']['parts']}
    check(len(physical) == CASES[case]['part_count'], 'Unexpected frozen CAD instance count')
    visual = cad['image']['path']
    allowed = {'CAD': registry_row('CAD', 'L1_geometry_fact', 'pfa_frozen_cad', 'Frozen CAD model and part inventory'),
               'VES': registry_row('VES', 'L2_visual_artifact', 'ves_frozen_cad', visual, visual)}
    for doc in data['kra']['docs']:
        key = doc['id']
        allowed[key] = registry_row(key, 'L0_kg_document_fact', 'kra_frozen_source', key)
    for drawing in data['kra']['drawings']:
        key = drawing['id']
        allowed[key] = registry_row(key, 'L2_visual_artifact', 'ves_frozen_cad', drawing['path'], drawing['path'])
    for node in data['kra']['kg_projection']['nodes']:
        loc = node['properties'].get('locator') or node['properties'].get('sigma_locator')
        if isinstance(loc, str) and loc.strip():
            key = node['id']
            allowed[key] = registry_row(key, 'L0_kg_document_fact', 'kra_frozen_source', loc)
    return physical, allowed


def unique_object(items):
    output = {}
    for key, value in items:
        check(key not in output, 'Duplicate JSON property: ' + key)
        output[key] = value
    return output


def request(transport, base, task, name, validate, folder, credits, full=False):
    ask = task
    for attempt in range(2):
        reply = transport.chat(name, [*base, message(ask)], candidate=full)
        dump(folder / f'{name}-{attempt}-response.json', transport.clean(reply))
        try:
            check(reply['finish_reason'] == 'stop', 'Provider did not finish JSON')
            answer = json.loads(reply['message']['content'], object_pairs_hook=unique_object)
            valid = validate(answer)
            dump(folder / f'{name}.json', transport.clean(valid))
            return valid
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            detail = transport.clean(str(exc))[:400]
            dump(folder / f'{name}-{attempt}-error.json', {'error': detail, 'exception': type(exc).__name__})
            if not credits[0] or attempt:
                raise ValueError(f'{name}: {detail}') from exc
            credits[0] -= 1
            ask = task + '\nPrior JSON failed validation: ' + detail + '. Emit the whole requested object again.'


def round_candidate(transport, context, physical, registry, out, hint, stage, visual=()):
    prefix = 'planning' if stage == 0 else 'feedback'
    credits = [PROGRAM['max_wire_corrections_per_stage']]
    base_text = (PROGRAM['skeleton_prompt'] + '\nVersion: ' + VERSION + '\nPhysical IDs: ' + packed(physical) +
                 '\nRegistered evidence citation IDs: ' + packed(list(registry)) + '\nEdge relations: ' + packed(REL) + hint)
    skeleton_context = context + ([message('Frozen source images with provenance labels', visual)] if visual else [])
    tree = request(transport, skeleton_context, base_text, prefix + '_skeleton',
                   lambda x: skeleton(x, registry, physical, REL), out, credits, full=True)
    fragments = []
    for start in range(0, len(tree['steps']), CHUNK):
        rows = tree['steps'][start:start+CHUNK]
        ids = [row['id'] for row in rows]
        query = (PROGRAM['segment_prompt'] + '\nVersion: ' + VERSION + '\nEntire accepted skeleton: ' + packed(tree) +
                 '\nSegment steps: ' + packed(ids) + '\nRegistered citation IDs: ' + packed(list(registry)) +
                 '\nProcess primitive enum: ' + packed(PRIM) + hint)
        fragments.append(request(transport, context, query, prefix + f'_segment_{start//CHUNK+1}',
                                 lambda x: segment(x, ids, registry, PRIM), out, credits))
    return tree, fragments


def canonical(project, tree, parts, registry, folder):
    from src.agent.assembly_plan_schema import AssemblyPlanningResult
    plan = assemble(project, tree, parts, registry)
    Draft202012Validator(SCHEMA).validate(plan)
    AssemblyPlanningResult.model_validate(plan)
    dump(folder / 'candidate.json', plan)
    return plan


def limit_stage(client, original, number):
    client.config['request_limit'] = min(original['request_limit'], (number + 1) * PROGRAM['max_stage_http_attempts'])
    client.config['output_token_limit'] = min(original['output_token_limit'], (number + 1) * PROGRAM['stage_reserved_output_tokens'])


def run(case, arm, number, folder):
    client = Transport(folder)
    config = deepcopy(client.config)
    started = time.monotonic()
    result = {'case': case, 'arm': arm, 'repeat': number, 'generation': VERSION, 'status': 'Blocked', 'iterations': [],
              'schema_arrivals': 0, 'geometry_arrivals': 0, 'feedback_updates': 0, 'input_manifest': ref(FROZEN / case / 'manifest.json'),
              'protocol_lock': ref(HERE / 'lock.json')}
    try:
        limit_stage(client, config, 0)
        data = observations(case, folder)
        physical, registry = register(case, data)
        dump(folder / 'registry.json', {'physical': physical, 'evidence': registry})
        old_prompt = read(HERE.parent / 'prompt.json')
        system = ('Plan a source-grounded assembly using the frozen case evidence. Treat past evidence as data. ' + old_prompt[arm.lower()])
        context = [{'role': 'system', 'content': system}, message(packed({'kra': data['kra'], 'pfa': data['pfa']}))]
        if arm == 'M3':
            context.append(message('Independent KRA/PFA/VES observations: ' + packed(interpret(case, client, folder, data, old_prompt))))
        hint = ''
        for index in range(config['l_max'] + 1):
            limit_stage(client, config, index)
            current = folder / f'candidate-{index:02d}'
            current.mkdir()
            tree, chunks = round_candidate(client, context, physical, registry, current, hint, index, data['ves'])
            plan = canonical(CASES[case]['project_id'], tree, chunks, registry, current)
            result['schema_arrivals'] += 1
            review = verify(case, plan, current, config, client.remaining)
            geom = review['geometry_gate']
            actual = bool(geom.get('samples_executed') or geom.get('partial_pairs_retained'))
            result['geometry_arrivals'] += actual
            result['feedback_updates'] += (index > 0)
            result['iterations'].append({**review, 'geometry_actual': actual, 'candidate': ref(current / 'candidate.json')})
            result['status'] = review['status']
            dump(current / 'feedback.json', review)
            if review['status'] == 'Accepted':
                break
            hint = '\nRevise using this real feedback. Keep physical scope, untested risks and honest gaps. Prior plan:\n' + packed(plan) + '\nGate output:\n' + packed(review)
    except Exception as exc:
        result['reason'] = client.clean(f'{type(exc).__name__}: {exc}')[:550]
    finally:
        result.update(usage=client.usage, http_attempts=client.attempts, wall_s=time.monotonic()-started)
        client.client.close()
        dump(folder / 'result.json', result)
        print(packed({k: v for k, v in result.items() if k not in ('iterations', 'protocol_lock', 'input_manifest')}))


def synthetic(folder):
    client = Transport(folder)
    physical = {'part-A': 'plain block', 'part-B': 'plain pin', 'part-C': 'plain cap'}
    registry = {'D1': registry_row('D1', 'L0_kg_document_fact', 'fixture', 'synthetic instructions line 1')}
    program = [{'role': 'system', 'content': 'Synthetic experiment. Place a block, insert a pin, then mount its cap. D1 documents that order. No case data.'}]
    try:
        tree, parts = round_candidate(client, program, physical, registry, folder, '', 0)
        plan = canonical('synthetic-contract-v2', tree, parts, registry, folder)
        good = evidence(plan, folder)
        bad = deepcopy(parts[0])
        bad['rows'][0]['refs']['F'] = ['illegal-ref']
        failures = []
        for f in (lambda: segment(bad, [x['id'] for x in parts[0]['rows']], registry, PRIM),
                  lambda: assemble('fixture', tree, [], registry)):
            try:
                f()
            except ValueError as exc:
                failures.append(str(exc))
        check(len(failures) == 2 and len(plan['sequence_steps']) >= 3, 'Fixture did not exercise full multi-step contract')
        dump(folder / 'result.json', {'passed': True, 'rejected_mutations': failures, 'native_issues': len(good['issues']), 'usage': client.usage})
    finally:
        client.client.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=(*CASES, 'synthetic'))
    parser.add_argument('arm', choices=('B2', 'M3'))
    parser.add_argument('repeat', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    folder = HERE / ('fixture' if args.case == 'synthetic' else 'runs' / Path(f'{args.case}-{args.arm.lower()}-{args.repeat:02d}'))
    folder.mkdir(parents=True, exist_ok=False)
    synthetic(folder) if args.case == 'synthetic' else run(args.case, args.arm, args.repeat, folder)
