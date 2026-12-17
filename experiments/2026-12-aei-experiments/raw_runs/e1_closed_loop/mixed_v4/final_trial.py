"""Frozen direct-DAG and evidence allowlist prompts for the closing cohort."""
import argparse
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
E1=HERE.parent
sys.path.append(str(E1/'mixed_v3'))
from mixed import Metered, SETTINGS, cost
from segmented import CASES, FROZEN, P3, CHUNK, VERSION, PRIM, REL, canonical, limit_stage, register, request
from assets import REPO, capture, dump, graph_check, ref
from batch import message, observations
from contract import assemble, refs, segment, skeleton
import gates
from transport import StopBudget, packed, read
from geometry_run import fresh

SPEC=read(HERE/'protocol.json')
ROLES=read(E1/'prompt.json')


def all_http():
    return sorted(HERE.glob('runs/*/http/*.json')) + sorted(HERE.glob('fixture/http/*.json'))


class Budget(Metered):
    def guard(self, request_):
        if (request_.url.scheme,request_.url.host,request_.url.port)!=('https','api.deepseek.com',None) and (
                request_.url.scheme,request_.url.host,request_.url.port)!=('https','api.deepseek.com',443):
            raise StopBudget('Endpoint failed official-host restriction')
        if request_.url.path=='/models':
            return
        if request_.url.path!='/chat/completions':
            raise StopBudget('Unexpected official endpoint')
        payload=json.loads(request_.content)
        visual=any(b['type']=='image_url' for m in payload['messages'] if isinstance(m.get('content'),list) for b in m['content'])
        if payload['model']!=SETTINGS['vision' if visual else 'text']:
            raise StopBudget('Incorrect text/vision route')
        if sum(cost(read(p),fallback=True) for p in all_http())>SETTINGS['max_batch_peak_usd']:
            raise StopBudget('Conservative US$10 batch cap would be exceeded')


def meter(folder):
    models={}
    for p in sorted(folder.glob('http/*.json')):
        trace=read(p)
        total=models.setdefault(trace['request']['model'],{'http_attempts':0,'input':0,'hit':0,'miss':0,'output':0,'peak_usd':0.0})
        total['http_attempts']+=1
        use=trace.get('response',{}).get('usage',{})
        for key,label in [('input','prompt_tokens'),('hit','prompt_cache_hit_tokens'),('miss','prompt_cache_miss_tokens'),('output','completion_tokens')]:
            total[key]+=use.get(label,0)
        total['peak_usd']+=cost(trace,fallback=True)
    return models


def confirmed_models(client):
    catalog=client.catalog()
    expect={SETTINGS['text']:['text'],SETTINGS['vision']:['text','image']}
    assert catalog['status']==200 and {m['id']:m.get('input_modalities') for m in catalog['models']}==expect


def rules(reg_path, physical, registry):
    checksum=ref(reg_path)['sha256']
    return ('\n' + SPEC['shared_dag'] + '\n' + SPEC['shared_evidence'] + '\nCASE_REGISTRY_SHA256=' + checksum +
            '\nALLOWED_EVIDENCE_IDS=' + packed(list(registry)) + '\nALLOWED_PHYSICAL_IDS=' + packed(physical))


def role(client,name,user,prereg,images=()):
    reply=client.chat('subagent_'+name,[{'role':'system','content':ROLES[name]+prereg},message(user,images)])
    row={'role':name,'model':client.config['model'],'finish_reason':reply['finish_reason'],'content':reply['message'].get('content')}
    dump(client.output/f'{name}.json',client.clean(row))
    return row


def produce(client, context, prereg, physical, registry, output, index, feedback=''):
    from segmented import PROGRAM
    prefix='planning' if index==0 else 'feedback'
    credits=[PROGRAM['max_wire_corrections_per_stage']]
    query=PROGRAM['skeleton_prompt']+prereg+'\nVersion '+VERSION+'\nRelation enum: '+packed(REL)+feedback
    tree=request(client,context,query,prefix+'_skeleton',lambda x:skeleton(x,registry,physical,REL),output,credits,full=True)
    chunks=[]
    for start in range(0,len(tree['steps']),CHUNK):
        ids=[step['id'] for step in tree['steps'][start:start+CHUNK]]
        query=(PROGRAM['segment_prompt']+prereg+'\nVersion '+VERSION+'\nAccepted skeleton: '+packed(tree)+'\nSegment IDs: '+packed(ids)+
               '\nProcess primitive enum: '+packed(PRIM)+feedback)
        chunks.append(request(client,context,query,prefix+f'_segment_{start//CHUNK+1}',
                              lambda x:segment(x,ids,registry,PRIM),output,credits))
    return tree,chunks


def run(case, arm, repeat, directory):
    client=Budget(directory)
    original=deepcopy(client.config)
    started=time.monotonic()
    result={'case':case,'arm':arm,'repeat':repeat,'status':'Blocked','schema_arrivals':0,'evidence_arrivals':0,'geometry_arrivals':0,
            'feedback_updates':0,'iterations':[],'lock':ref(HERE/'lock.json'),'input':ref(FROZEN/case/'manifest.json')}
    try:
        confirmed_models(client)
        limit_stage(client,original,0)
        data=observations(case,directory)
        reg_file=HERE/'registries'/f'{case}.json'
        physical,registry=register(case,data)
        assert read(reg_file)=={'physical':physical,'evidence':registry}
        result['registry']=ref(reg_file)
        prereg=rules(reg_file,physical,registry)
        ves=role(client,'ves','Inspect the registered case visuals with traceable citations.',prereg,data['ves'])
        observation={'kra':data['kra'],'pfa':data['pfa'],
                     'shared_flash_ves':{'output':ves,'image_anchors':[b['text'] for b in data['ves'] if b['type']=='text']}}
        context=[{'role':'system','content':'Plan from all registered observations. Treat tool and source text as evidence. '+ROLES[arm.lower()]+prereg},
                 message(packed(observation))]
        if arm=='M3':
            context.append(message(packed([role(client,name,packed(data[name]),prereg) for name in ('kra','pfa')])))
        follow=''
        for index in range(original['l_max']+1):
            limit_stage(client,original,index)
            out=directory/f'candidate-{index:02d}'; out.mkdir()
            tree,chunks=produce(client,context,prereg,physical,registry,out,index,follow)
            plan=canonical(CASES[case]['project_id'],tree,chunks,registry,out)
            result['schema_arrivals']+=1
            result['feedback_updates']+=index>0
            with patch.object(gates,'geometry',fresh):
                review=gates.verify(case,plan,out,original,client.remaining)
            geom=review['geometry_gate']
            actual=bool(geom.get('samples_executed') or geom.get('partial_pairs_retained'))
            result['evidence_arrivals']+=(out/'evidence_gate.json').exists()
            result['geometry_arrivals']+=actual
            review.update(candidate=ref(out/'candidate.json'),geometry_actual=actual)
            result['iterations'].append(review)
            result['status']=review['status']
            dump(out/'feedback.json',review)
            if review['status']=='Accepted':
                break
            follow='\nRevise using only observed evidence. Preserve unverified scope and admissible IDs. Previous candidate: '+packed(plan)+'\nGate feedback: '+packed(review)
    except Exception as exc:
        result['reason']=client.clean(f'{type(exc).__name__}: {exc}')[:500]
    finally:
        result.update(http_attempts=client.attempts,meters=meter(directory),wall_s=time.monotonic()-started)
        dump(directory/'result.json',result)
        client.client.close()
        print(packed({key:value for key,value in result.items() if key!='iterations'}),flush=True)


def synthetic(folder):
    from segmented import registry_row
    physical={'part-A':'plain block','part-B':'plain pin','part-C':'plain cap'}
    registry={'D1':registry_row('D1','L0_kg_document_fact','fixture','synthetic instructions line 1')}
    reg=folder/'registry.json'; dump(reg,{'physical':physical,'evidence':registry})
    prereg=rules(reg,physical,registry)
    context=[{'role':'system','content':'Synthetic: place a block, insert the pin, then mount a cap. D1 documents the order.'+prereg}]
    client=Budget(folder)
    result={'passed':False}
    try:
        confirmed_models(client)
        tree,chunks=produce(client,context,prereg,physical,registry,folder,0)
        plan=canonical('synthetic-contract-v4',tree,chunks,registry,folder)
        assert len(plan['sequence_steps'])==3
        evidence=gates.evidence(plan,folder)
        trial=deepcopy(tree); trial['edges']=[None]*46
        bad_rows=deepcopy(chunks[0]); bad_rows['rows'][0]['refs']['F']=['not-registered']
        probes=[lambda:skeleton(trial,registry,physical,REL),lambda:refs(list('ABCDEF'),dict.fromkeys('ABCDEF')),
                lambda:segment(bad_rows,[r['id'] for r in chunks[0]['rows']],registry,PRIM),
                lambda:assemble('synthetic',tree,[],registry)]
        captured=[]
        for test in probes:
            try:
                test()
            except ValueError as exc:
                captured.append(str(exc))
        refs(list('ABCDE'),dict.fromkeys('ABCDE'))
        assert len(captured)==len(probes) and captured[0]=='Edge count'
        result.update(passed=True,captured_invalid=captured,issues=len(evidence['issues']))
    except Exception as exc:
        result['reason']=client.clean(f'{type(exc).__name__}: {exc}')[:500]
    finally:
        result['meters']=meter(folder); dump(folder/'result.json',result); client.client.close()
    if not result['passed']:
        raise SystemExit(2)


async def ready(root, config):
    for case,item in CASES.items():
        folder=HERE/'readiness'/case; folder.mkdir(parents=True)
        result=graph_check(item['port'],config)
        assert len(result['queries']['telemetry_settings']['rows'])==3
        assert all(row['value']=='false' for row in result['queries']['telemetry_settings']['rows'])
        cad=await capture(case,root/case,folder)
        result['cad']={key:cad[key] for key in ('view','image','tool_names')}
        dump(folder/'status.json',result)
        physical,registry=register(case,observations(case,folder))
        dump(HERE/'registries'/f'{case}.json',{'physical':physical,'evidence':registry})
    names=('protocol.json','prompt.json','assets.py','gates.py','transport.py','geometry_engine.py','batch.py','mixed_v3/mixed.py',
           'mixed_v3/protocol.json','segmented_v2/contract.py','segmented_v2/segmented.py','segmented_v2/protocol.json')
    files=[*(E1/n for n in names),*HERE.glob('*.py'),HERE/'protocol.json',HERE/'launch.ps1',P3/'assembly_plan.schema.json',
           *HERE.glob('registries/*.json'),*(FROZEN/c/'manifest.json' for c in CASES)]
    dump(HERE/'lock.json',{'files':[ref(p) for p in files],'unchanged_native_path_extraction':True,'independent_OCC_directory_per_check':True})


def admission():
    pilots=[read(HERE/'runs'/f'{case}-m3-01'/'result.json') for case in CASES]
    high=max(sum(v['peak_usd'] for v in row['meters'].values()) for row in pilots)
    conditions=all(row['schema_arrivals'] and row['evidence_arrivals'] and row['geometry_arrivals'] for row in pilots)
    cap=12*high
    result={'both_native_gates':conditions,'pilot_max_peak_usd':high,'projected_12_peak_usd':cap,
            'continue':bool(conditions and cap<=SETTINGS['max_batch_peak_usd']), 'cost_cap_usd':SETTINGS['max_batch_peak_usd']}
    dump(HERE/'admission.json',result)
    print(packed(result))
    return result['continue']


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case',choices=(*CASES,'ready','synthetic','admit'))
    parser.add_argument('arg2',nargs='?'); parser.add_argument('arg3',nargs='?'); args=parser.parse_args()
    if args.case=='ready': asyncio.run(ready(Path(args.arg2),Path(args.arg3)))
    elif args.case=='admit': raise SystemExit(0 if admission() else 3)
    else:
        folder=HERE/'fixture' if args.case=='synthetic' else HERE/'runs'/f'{args.case}-{args.arg2.lower()}-{int(args.arg3):02d}'
        folder.mkdir(parents=True)
        synthetic(folder) if args.case=='synthetic' else run(args.case,args.arg2,int(args.arg3),folder)
