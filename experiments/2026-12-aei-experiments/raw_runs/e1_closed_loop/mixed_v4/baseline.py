"""Deterministic B1 from uniquely mapped CAD parts and explicit station precedences."""
from collections import defaultdict
import graphlib
import heapq
import re
import sys
import time
import unicodedata
from unittest.mock import patch

from final_trial import CASES, FROZEN, HERE, VERSION, dump, gates, read, ref, fresh


def normalized(name):
    leaf=unicodedata.normalize('NFKC',name.split('/')[-1]).strip().casefold()
    return re.sub(r'#(\d+)$',r' \1',leaf)


def build(case):
    case_folder=FROZEN/case
    cad=read(case_folder/'cad.json')['parts']['parts']
    kg=read(case_folder/'kg_projection.json')
    by_name=defaultdict(list)
    for item in cad:
        by_name[normalized(item['name'])].append(item['id'])
    unique={}
    for item in kg['nodes']:
        if 'Part' not in item['labels'] or not item['properties'].get('name'):
            continue
        matches=by_name[normalized(item['properties']['name'])]
        if len(matches)==1:
            unique[item['id']]=matches[0]
    stations=defaultdict(set)
    for edge in kg['edges']:
        if edge['type']=='OPERATES_ON' and edge['dst'] in unique:
            stations[edge['src']].add(unique[edge['dst']])
    exact={}
    for edge in kg['edges']:
        source=edge['props'].get('source_line') or edge['props'].get('sigma_locator')
        if edge['type']!='PRECEDES' or not source:
            continue
        for a in stations[edge['src']]:
            for b in stations[edge['dst']] - stations[edge['src']]:
                if a != b:
                    exact.setdefault((a,b),source)
    parents={p['id']:set() for p in cad}
    for a,b in exact:
        parents[b].add(a)
    ordering=graphlib.TopologicalSorter(parents)
    number=lambda p:int(p.split('-')[-1])
    unsolved=[]
    try:
        ordering.prepare()
    except graphlib.CycleError as exc:
        unsolved=exc.args[1]
    ready=[(number(k),k) for k in ordering.get_ready()]
    heapq.heapify(ready)
    queue=[]
    while ready:
        _,part=heapq.heappop(ready); queue.append(part); ordering.done(part)
        for key in ordering.get_ready(): heapq.heappush(ready,(number(key),key))
    missing=set(parents)-set(queue)
    queue.extend(sorted(missing,key=number))
    ids={part:f'S{i}' for i,part in enumerate(queue,1)}
    steps=[{'step_id':ids[part],'label':'Place '+part,'operation':'Provisional placement from frozen CAD identity',
            'process_primitive':'loading','interface_spec':{'moving_part_ids':[part],'base_part_ids':sorted(parents[part],key=number)}} for part in queue]
    refs=[]; edges=[]
    for i,((a,b),source) in enumerate(sorted(exact.items()),1):
        tag=f'B1-KG-{i}'
        refs.append({'evidence_id':tag,'source_tool':'fixed_kg_precedence','source_locator':str(source),
                     'evidence_level':'L_KG_traceable_triple','summary':'Registered station precedence for uniquely mapped CAD parts'})
        edges.append({'edge_id':f'E{i}','source':ids[a],'target':ids[b],'dependency_type':'kg_process_precedence',
                      'rationale':'Explicit frozen PRECEDES and unique OPERATES_ON identity',
                      'evidence_ids':[tag],'source_rule':'explicit_kg_precedes','constraint_strength':'hard','is_hard_constraint':True})
    plan={'schema_version':'step-to-process/assembly-plan/v1','project_id':CASES[case]['project_id'],
          'part_analyses':[{'part_id':part} for part in queue], 'sequence_steps':steps,'evidence_trace':refs,
          'constraint_dag':{'nodes':[{'node_id':s['step_id'],'label':s['label']} for s in steps],'edges':edges,
                            'unresolved_cycles':[' → '.join(unsolved)] if unsolved else []},
          'knowledge_gaps':[{'gap_id':'B1-G1','target':'plan','reason':'CAD identity and station precedence do not establish detailed assembly interfaces.'}]}
    return plan,{'unique_kg_aliases':unique,'explicit_part_edges':len(exact),'cycle_or_downstream_unplaced':sorted(missing,key=number),
                 'tie_break':'ascending numeric physical instance ID among currently ready parts'}


if __name__=='__main__':
    case=sys.argv[1]; repeat=int(sys.argv[2]); started=time.monotonic()
    assert read(HERE/'admission.json')['continue']
    folder=HERE/'runs'/f'{case}-b1-{repeat:02d}'; folder.mkdir(parents=True)
    plan,trace=build(case)
    dump(folder/'candidate.json',plan); dump(folder/'deterministic.json',trace)
    config=read(HERE.parent/'protocol.json')
    with patch.object(gates,'geometry',fresh):
        result=gates.verify(case,plan,folder,config,lambda:config['wall_s']-(time.monotonic()-started))
    geom=result['geometry_gate']
    dump(folder/'result.json',{'case':case,'arm':'B1','repeat':repeat,'iterations':[result],'status':result['status'],
        'schema_arrivals':1,'evidence_arrivals':1,'geometry_arrivals':int(bool(geom.get('samples_executed') or geom.get('partial_pairs_retained'))),
        'feedback_updates':0,'http_attempts':0,'meters':{},'wall_s':time.monotonic()-started,
        'input':ref(FROZEN/case/'manifest.json'),'lock':ref(HERE/'lock.json')})
