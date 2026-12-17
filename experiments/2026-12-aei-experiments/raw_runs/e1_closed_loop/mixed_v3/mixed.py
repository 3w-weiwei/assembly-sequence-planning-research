"""Pro text with the same Flash VES service for both arms, under one measured budget."""
import argparse
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / 'segmented_v2'))
from segmented import (CASES, FROZEN, P3, PROGRAM, PRIM, VERSION, canonical, limit_stage, register,
                       round_candidate, segment, assemble)
from assets import capture, dump, graph_check, ref
from batch import message, observations
from gates import evidence, verify
from transport import StopBudget, Transport, packed, read

SETTINGS = read(HERE / 'protocol.json')


def cost(trace, fallback=False):
    req = trace['request']
    hit, miss, output = SETTINGS['peak'][req['model']]
    usage = trace.get('response', {}).get('usage')
    if usage:
        cached = usage.get('prompt_cache_hit_tokens', 0)
        uncached = usage.get('prompt_cache_miss_tokens', max(0, usage.get('prompt_tokens', 0)-cached))
        return (cached*hit + uncached*miss + usage.get('completion_tokens', 0)*output) / 1e6
    if fallback and (trace.get('http_status') is None or trace.get('http_status') == 200):
        return (trace['input_admission_reservation']*miss + req['max_tokens']*output) / 1e6
    return 0.0


def all_http():
    return sorted(HERE.glob('runs/*/http/*.json')) + sorted(HERE.glob('fixture/http/*.json'))


class Metered(Transport):
    def __init__(self, folder):
        super().__init__(folder)
        self.client.event_hooks['request'].append(self.guard)

    def guard(self, request):
        if request.url.scheme != 'https' or request.url.host != 'api.deepseek.com' or request.url.port not in (None, 443):
            raise StopBudget('Unofficial endpoint blocked')
        if request.url.path == '/models':
            return
        if request.url.path != '/chat/completions':
            raise StopBudget('Unexpected endpoint')
        payload = json.loads(request.content)
        visual = any(block['type'] == 'image_url' for item in payload['messages'] if isinstance(item.get('content'), list) for block in item['content'])
        if payload['model'] != SETTINGS['vision' if visual else 'text']:
            raise StopBudget('Incorrect role-to-model routing')
        projected = sum(cost(read(path), fallback=True) for path in all_http())
        if projected > SETTINGS['max_batch_peak_usd']:
            raise StopBudget(f'Batch peak cost including pending request would be US${projected:.4f}')

    def chat(self, stage, messages, **kwargs):
        self.config['model'] = SETTINGS['vision' if stage == 'subagent_ves' else 'text']
        return super().chat(stage, messages, **kwargs)


def summarize(folder):
    totals = {}
    for path in sorted(folder.glob('http/*.json')):
        trace = read(path)
        row = totals.setdefault(trace['request']['model'], {'http_records': 0, 'input': 0, 'hit': 0, 'miss': 0, 'output': 0, 'peak_usd': 0.0})
        row['http_records'] += 1
        row['peak_usd'] += cost(trace, fallback=True)
        u = trace.get('response', {}).get('usage', {})
        for label, key in (('input', 'prompt_tokens'), ('hit', 'prompt_cache_hit_tokens'), ('miss', 'prompt_cache_miss_tokens'), ('output', 'completion_tokens')):
            row[label] += u.get(key, 0)
    return totals


def task(client, name, prompt, payload, visual=()):
    reply = client.chat('subagent_' + name, [{'role':'system', 'content':prompt}, message(payload, visual)])
    result = {'role': name, 'model': client.config['model'], 'finish_reason': reply['finish_reason'], 'content': reply['message']['content']}
    dump(client.output / (name + '.json'), client.clean(result))
    return result


def run(case, arm, repeat, folder):
    client = Metered(folder)
    bounds = deepcopy(client.config)
    begin = time.monotonic()
    result = {'case':case, 'arm':arm, 'repeat':repeat, 'status':'Blocked', 'schema_arrivals':0, 'evidence_arrivals':0,
              'geometry_arrivals':0, 'feedback_updates':0, 'iterations':[], 'lock':ref(HERE/'lock.json')}
    try:
        listing = client.catalog()
        assert listing['status'] == 200
        assert {v['id']: v['input_modalities'] for v in listing['models']} == {SETTINGS['vision']: ['text','image'], SETTINGS['text']: ['text']}
        limit_stage(client, bounds, 0)
        data = observations(case, folder)
        result['input'] = ref(FROZEN / case / 'manifest.json')
        physical, registry = register(case, data)
        dump(folder/'registry.json', {'physical':physical, 'evidence':registry})
        roles = read(HERE.parent/'prompt.json')
        ves = task(client, 'ves', roles['ves'], 'Inspect registered source images and report traceable observations.', data['ves'])
        visual_tool = {'output': ves, 'image_anchors': [item['text'] for item in data['ves'] if item['type']=='text']}
        context = [{'role':'system', 'content':SETTINGS['shared_text_instruction'] + '\n' + roles[arm.lower()]},
                   message(packed({'kra':data['kra'], 'pfa':data['pfa'], 'shared_flash_ves':visual_tool}))]
        if arm == 'M3':
            advice = [task(client, role, roles[role], packed(data[role])) for role in ('kra','pfa')]
            context.append(message(packed(advice)))
        prompt = ''
        for index in range(bounds['l_max']+1):
            limit_stage(client, bounds, index)
            part = folder/f'candidate-{index:02d}'; part.mkdir()
            tree, chunks = round_candidate(client, context, physical, registry, part, prompt, index)
            plan = canonical(CASES[case]['project_id'], tree, chunks, registry, part)
            result['schema_arrivals'] += 1
            result['feedback_updates'] += index > 0
            review = verify(case, plan, part, bounds, client.remaining)
            result['evidence_arrivals'] += (part/'evidence_gate.json').exists()
            geom = review['geometry_gate']
            actual = bool(geom.get('samples_executed') or geom.get('partial_pairs_retained'))
            result['geometry_arrivals'] += actual
            review.update(candidate=ref(part/'candidate.json'), geometry_actual=actual)
            result['iterations'].append(review)
            result['status'] = review['status']
            dump(part/'feedback.json', review)
            if review['status'] == 'Accepted':
                break
            prompt = '\nRevise under actual feedback; preserve scope and uncertainty. Prior candidate: ' + packed(plan) + '\nFeedback: ' + packed(review)
    except Exception as exc:
        result['reason'] = client.clean(f'{type(exc).__name__}: {exc}')[:480]
    finally:
        result.update(http_attempts=client.attempts, meters=summarize(folder), wall_s=time.monotonic()-begin)
        client.client.close()
        dump(folder/'result.json', result)
        print(packed({k:v for k,v in result.items() if k != 'iterations'}))


def synthetic(folder):
    client = Metered(folder)
    physical = {'part-A':'plain block', 'part-B':'plain pin', 'part-C':'plain cap'}
    from segmented import registry_row
    registry = {'D1':registry_row('D1','L0_kg_document_fact','fixture','synthetic instructions line 1')}
    context = [{'role':'system', 'content':SETTINGS['shared_text_instruction'] + ' Synthetic experiment. Place a block, insert a pin, then mount its cap. D1 documents that order. No case data.'}]
    record = {'passed':False}
    try:
        catalog = client.catalog()
        assert catalog['status'] == 200 and {SETTINGS['text'], SETTINGS['vision']} <= {v['id'] for v in catalog['models']}
        tree, parts = round_candidate(client, context, physical, registry, folder, '', 0)
        plan = canonical('synthetic-contract-v3', tree, parts, registry, folder)
        assert len(plan['sequence_steps']) == 3
        er = evidence(plan, folder)
        bad = deepcopy(parts[0]); bad['rows'][0]['refs']['prim'] = ['invalid']
        rejected = 0
        for f in (lambda: segment(bad, [s['id'] for s in tree['steps']], registry, PRIM), lambda: assemble('fixture',tree,[],registry)):
            try:
                f()
            except ValueError:
                rejected += 1
        assert rejected == 2
        record.update(passed=True, rejected_mutations=rejected, native_issues=len(er['issues']))
    except Exception as exc:
        record['reason'] = client.clean(f'{type(exc).__name__}: {exc}')[:480]
    finally:
        record['meters'] = summarize(folder)
        dump(folder/'result.json',record)
        client.client.close()
    if not record['passed']:
        raise SystemExit(2)


async def ready(root, config):
    for case, item in CASES.items():
        folder = HERE/'readiness'/case; folder.mkdir(parents=True)
        status = graph_check(item['port'],config)
        assert len(status['queries']['telemetry_settings']['rows']) == 3
        assert all(r['value']=='false' for r in status['queries']['telemetry_settings']['rows'])
        cad = await capture(case,root/case,folder)
        status['cad'] = {key:cad[key] for key in ('view','image','tool_names')}
        dump(folder/'status.json',status)
    files = [*HERE.glob('*.py'), HERE/'protocol.json', HERE/'launch.ps1', HERE.parent/'protocol.json', HERE.parent/'prompt.json',
             *(HERE.parent/f for f in ('assets.py','transport.py','gates.py','geometry_engine.py','batch.py','segmented_v2/contract.py','segmented_v2/segmented.py')),
             P3/'assembly_plan.schema.json', *(FROZEN/c/'manifest.json' for c in CASES)]
    dump(HERE/'lock.json',{'files':[ref(p) for p in files]})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('case', choices=(*CASES,'synthetic','ready'))
    p.add_argument('arg2'); p.add_argument('arg3'); a=p.parse_args()
    if a.case == 'ready':
        asyncio.run(ready(Path(a.arg2),Path(a.arg3)))
    else:
        folder=HERE/'fixture' if a.case=='synthetic' else HERE/'runs'/f'{a.case}-{a.arg2.lower()}-{int(a.arg3):02d}'
        folder.mkdir(parents=True)
        synthetic(folder) if a.case=='synthetic' else run(a.case,a.arg2,int(a.arg3),folder)
