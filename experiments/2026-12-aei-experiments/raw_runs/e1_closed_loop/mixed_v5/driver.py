"""Close E1 using the approved CAD binding and scoped wire recovery changes."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
E1 = HERE.parent
sys.path.insert(0, str(E1/'mixed_v4'))
import final_trial as previous
from baseline import build as build_baseline
from contract import segment as old_segment
from segmented import PROGRAM, SCHEMA, unique_object
from jsonschema import Draft202012Validator

CASES, FROZEN, REPO = previous.CASES, previous.FROZEN, previous.REPO
dump, ref, read, packed = previous.dump, previous.ref, previous.read, previous.packed
SETTINGS = previous.SETTINGS
SPEC = read(HERE/'protocol.json')
old_rules = previous.rules


class InvalidIdentifier(ValueError):
    pass


def case_rules(reg_path, physical, registry):
    instance_ids = list(physical)
    enum = {'type':'array','uniqueItems':True,'items':{'type':'string','enum':instance_ids}}
    return (old_rules(reg_path,physical,registry) + '\nPART_INSTANCE_IDS=' + packed(instance_ids) + '\n' + SPEC['binding'] +
            '\nSkeleton role field schema: ' + packed({'base':enum,'moving':enum}) +
            '\nAttribute role field schema: ' + packed({'base_parts':enum,'moving_parts':enum}) + '\n' + SPEC['example'])


def verify_segment(raw, steps, physical, registry):
    ids=[row['id'] for row in steps]
    if not isinstance(raw,dict) or not isinstance(raw.get('rows'),list):
        raise ValueError('Expected segment object and rows array')
    for row in raw['rows']:
        if not isinstance(row,dict):
            raise ValueError('Expected row object')
        for field in ('base_parts','moving_parts'):
            values=row.get(field)
            if not isinstance(values,list):
                raise ValueError(f"{row.get('id')}.{field} requires an array")
            invalid=[value for value in values if isinstance(value,str) and value not in physical]
            if invalid:
                raise InvalidIdentifier(f"{row.get('id')}.{field}: unregistered physical ID {invalid[0]}")
        for key,values in (row['refs'].items() if isinstance(row.get('refs'),dict) else []):
            if isinstance(values,list):
                invalid=[value for value in values if isinstance(value,str) and value not in registry]
                if invalid:
                    raise InvalidIdentifier(f"{row.get('id')}.refs.{key}: unregistered evidence ID {invalid[0]}")
    old={'version':raw.get('version'),'rows':[{k:v for k,v in row.items() if k not in ('base_parts','moving_parts')} for row in raw['rows']]}
    if set(raw)!=set(old):
        raise ValueError('Unexpected segment envelope fields')
    old_segment(old,ids,registry,previous.PRIM)
    for row,frozen in zip(raw['rows'],steps):
        if row['base_parts']!=frozen['base'] or row['moving_parts']!=frozen['moving']:
            raise ValueError(f"{row['id']} roles differ from accepted skeleton")
    return raw


def request_segment(client, context, query, name, steps, physical, registry, out, credits, retained):
    ask=query
    correction=None
    for attempt in range(2):
        reply=client.chat(name,[*context,previous.message(ask)])
        dump(out/f'{name}-{attempt}-response.json',client.clean(reply))
        try:
            if reply.get('finish_reason')!='stop':
                raise ValueError('Provider did not finish JSON')
            value=json.loads(reply['message']['content'],object_pairs_hook=unique_object)
            result=verify_segment(value,steps,physical,registry)
        except (ValueError,KeyError,TypeError,AttributeError) as exc:
            detail=client.clean(str(exc))[:400]
            dump(out/f'{name}-{attempt}-error.json',{'error':detail,'exception':type(exc).__name__})
            if correction:
                dump(out/f'{name}-recovery.json',{**correction,'passed':False,'unchanged':[ref(path) for path in retained]})
            if attempt or (not isinstance(exc,InvalidIdentifier) and not credits[0]):
                raise ValueError(f'{name}: {detail}') from exc
            targeted=isinstance(exc,InvalidIdentifier)
            if not targeted:
                credits[0]-=1
            correction={'target':name,'kind':'single_segment_invalid_id' if targeted else 'original_structure_credit',
                        'error':detail,'retained_prior':[ref(path) for path in retained]}
            dump(out/f'{name}-recovery.json',{**correction,'passed':None})
            ask=query+'\nRegenerate only this segment. The prior JSON failed: '+detail
            continue
        dump(out/f'{name}.json',client.clean(result))
        if correction:
            unchanged=[ref(path) for path in retained]
            assert unchanged==correction['retained_prior']
            dump(out/f'{name}-recovery.json',{**correction,'passed':True,'unchanged':unchanged})
        return result


def produce(client, context, prereg, physical, registry, output, index, feedback=''):
    prefix='planning' if index==0 else 'feedback'
    credits=[PROGRAM['max_wire_corrections_per_stage']]
    query=PROGRAM['skeleton_prompt']+prereg+'\nVersion '+previous.VERSION+'\nRelation enum: '+packed(previous.REL)+feedback
    skeleton_name=prefix+'_skeleton'
    tree=previous.request(client,context,query,skeleton_name,lambda x:previous.skeleton(x,registry,physical,previous.REL),output,credits,full=True)
    retained=[output/f'{skeleton_name}.json']
    chunks=[]
    for start in range(0,len(tree['steps']),previous.CHUNK):
        name=prefix+f'_segment_{start//previous.CHUNK+1}'
        steps=tree['steps'][start:start+previous.CHUNK]
        query=(PROGRAM['segment_prompt']+' In addition each row MUST contain base_parts and moving_parts arrays copied verbatim '
               'from this accepted skeleton. The new role fields are required. '+prereg+'\nVersion '+previous.VERSION+
               '\nAccepted skeleton: '+packed(tree)+'\nSegment IDs: '+packed([row['id'] for row in steps])+
               '\nProcess primitive enum: '+packed(previous.PRIM)+feedback)
        accepted=request_segment(client,context,query,name,steps,physical,registry,output,credits,retained)
        chunks.append(accepted)
        retained.append(output/f'{name}.json')
    dump(output/'binding.json',{'mapping':[{'id':row['id'],'base_part_ids':row['base_parts'],'moving_part_ids':row['moving_parts']}
                                          for chunk in chunks for row in chunk['rows']], 'inputs':[ref(path) for path in retained]})
    return tree,chunks


def canonical(project, tree, chunks, registry, folder):
    attrs=[{'version':chunk['version'],'rows':[{k:v for k,v in row.items() if k not in ('base_parts','moving_parts')} for row in chunk['rows']]}
           for chunk in chunks]
    plan=original_canonical(project,tree,attrs,registry,folder)
    bind=read(folder/'binding.json')['mapping']
    assert all(step['step_id']==row['id'] and all(step['interface_spec'][k]==row[k] for k in ('base_part_ids','moving_part_ids'))
               for step,row in zip(plan['sequence_steps'],bind)) and len(plan['sequence_steps'])==len(bind)
    return plan


original_canonical=previous.canonical
previous.HERE=HERE
previous.rules=case_rules
previous.produce=produce
previous.canonical=canonical


async def ready(root, config):
    await previous.ready(root,config)
    lock=read(HERE/'lock.json')
    lock['files'] += [ref(E1/'mixed_v4'/name) for name in ('baseline.py','final_trial.py','geometry_run.py','protocol.json')]
    for case,count in [('vise',15),('battery',19)]:
        path=FROZEN/case/'cad.json'
        ids=list(read(HERE/'registries'/f'{case}.json')['physical'])
        assert ids==[part['id'] for part in read(path)['parts']['parts']] and len(set(ids))==count
        dump(HERE/'registries'/f'{case}_instances.json',{'source':ref(path),'part_instance_ids':ids})
        lock['files'].append(ref(HERE/'registries'/f'{case}_instances.json'))
    dump(HERE/'lock.json',lock)


def offline(case, repeat, folder):
    begun=time.monotonic()
    plan,details=build_baseline(case)
    Draft202012Validator(SCHEMA).validate(plan)
    dump(folder/'candidate.json',plan)
    dump(folder/'deterministic.json',{**details,'immutable_inputs':[ref(FROZEN/case/name) for name in
          ('manifest.json','cad.json','kg_projection.json','source_text.json')],
          'formal_rule':ref(E1/'mixed_v4/baseline.py'),'llm_calls':0})
    with patch.object(previous.gates,'geometry',previous.fresh):
        cfg=read(E1/'protocol.json')
        result=previous.gates.verify(case,plan,folder,cfg,lambda:cfg['wall_s']-(time.monotonic()-begun))
    geom=result['geometry_gate']
    actual=bool(geom.get('samples_executed') or geom.get('partial_pairs_retained'))
    result.update(candidate=ref(folder/'candidate.json'),geometry_actual=actual)
    dump(folder/'result.json',{'case':case,'arm':'B1','repeat':repeat,'status':result['status'],'iterations':[result],
          'schema_arrivals':1,'evidence_arrivals':1,'geometry_arrivals':int(actual),'feedback_updates':0,'http_attempts':0,
          'meters':{},'wall_s':time.monotonic()-begun,'input':ref(FROZEN/case/'manifest.json'),'lock':ref(HERE/'lock.json')})


def admission():
    pilots=[read(HERE/'runs'/f'{case}-m3-01'/'result.json') for case in CASES]
    high=max(sum(v['peak_usd'] for v in row['meters'].values()) for row in pilots)
    reached=[r['case'] for r in pilots if r['schema_arrivals'] and r['evidence_arrivals'] and r['geometry_arrivals']]
    cap=12*high
    result={'complete_native_chain_cases':reached,'pilot_max_peak_usd':high,'projected_12_peak_usd':cap,
            'continue':bool(reached and cap<=SETTINGS['max_batch_peak_usd']),'cost_cap_usd':SETTINGS['max_batch_peak_usd']}
    dump(HERE/'admission.json',result)
    print(packed(result),flush=True)
    return result['continue']


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('case',choices=(*CASES,'ready','synthetic','admit'))
    p.add_argument('arg2',nargs='?'); p.add_argument('arg3',nargs='?'); a=p.parse_args()
    if a.case=='ready':
        asyncio.run(ready(Path(a.arg2),Path(a.arg3)))
    elif a.case=='admit':
        raise SystemExit(0 if admission() else 3)
    else:
        folder=HERE/'fixture' if a.case=='synthetic' else HERE/'runs'/f'{a.case}-{a.arg2.lower()}-{int(a.arg3):02d}'
        folder.mkdir(parents=True)
        if a.case=='synthetic': previous.synthetic(folder)
        elif a.arg2=='B1': offline(a.case,int(a.arg3),folder)
        else: previous.run(a.case,a.arg2,int(a.arg3),folder)
