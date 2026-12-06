from pathlib import Path
import json
ROOT=Path(__file__).resolve().parent
d=json.loads((ROOT/'neo4j_readonly_snapshot.json').read_text(encoding='utf-8'))
ns={n['id'].split(':')[-1]:n for n in d['nodes']}
short=lambda ident:ident.split(':')[-1]
geoparts=[k for k,n in ns.items() if 'Part' in n['labels'] and 'topo_face_count' in n['props']]
params=[k for k,n in ns.items() if 'Parameter' in n['labels']]
param_parts=[short(e['source']) for e in d['edges'] if e['type']=='HAS_PARAMETER']
specs=[
 {'slug':'01_装配层次与实例映射','title':'装配层次与实例映射',
  'purpose':'完整CAD装配层次、15个零件实例，以及螺杆语义节点与STEP组件的映射。',
  'ids':['2324','2325',*geoparts,'1949','2313','2314'],
  'types':['HAS_ASSEMBLY','HAS_COMPONENT','MAPS_TO']},
 {'slug':'02_关键参数与图纸来源','title':'关键参数与图纸来源',
  'purpose':'七项尺寸参数与对应零件、图纸来源和装配体的关联。',
  'ids':['1949',*param_parts,*params,'1952','1954','1950','2312','2296'],
  'types':['HAS_COMPONENT','HAS_PARAMETER','FROM_SOURCE']},
 {'slug':'03_装配要求动作与工具','title':'装配要求、动作与工具',
  'purpose':'清洗、润滑、按规定扭矩紧固等规则，相关动作、工具及说明书文本来源。',
  'ids':['1964','1965','1966','1972','1967','1968','1973','1974','1991','1992','1993',
         '2006','2015','2036','2004','2005','2013','2014','2034','2035'],
  'types':['HAS_STEP','CONTAINS','HAS_ACTION','USES_TOOL','FROM_SOURCE','HAS_OPEN_CLAIM','CLAIM_TARGET']},
 {'slug':'04_连接类型与跨模态追溯','title':'连接类型与跨模态追溯',
  'purpose':'四类连接语义、规范零件、STEP组件、CAD零件与图纸的对应关系。',
  'ids':['1949','2294','2302','2313','2318','1960','1961','1962','1963',
         '2295','2303','2314','2319','2327','193','1826','1918','2296','2315','2312'],
  'types':['HAS_COMPONENT','JOINED_BY','MAPS_TO','FROM_SOURCE']},
]
graphs=[]
for s in specs:
 ids=list(dict.fromkeys(s['ids']));selected=set(ids)
 assert len(ids)==20,(s['slug'],len(ids))
 es=[]
 for e in d['edges']:
  a,b=short(e['source']),short(e['target'])
  if a not in selected or b not in selected or e['type'] not in s['types'] or a==b:continue
  if s['slug'].startswith('03') and e['type']=='FROM_SOURCE' and a=='1964':continue
  if s['slug'].startswith('04') and e['type']=='FROM_SOURCE' and 'Image' not in ns[b]['labels']:continue
  es.append(e)
 # Every selected view must remain connected, and every edge must be source-exact.
 adj={k:set() for k in ids}
 for e in es:a,b=short(e['source']),short(e['target']);adj[a].add(b);adj[b].add(a)
 reached={ids[0]};todo=[ids[0]]
 while todo:
  for k in adj[todo.pop()]-reached:reached.add(k);todo.append(k)
 assert len(reached)==20,(s['slug'],'disconnected',set(ids)-reached)
 graphs.append({**s,'nodes':[ns[k] for k in ids],'edges':es})
 print(s['slug'],len(ids),'nodes',len(es),'relationships')
(ROOT/'selected_subgraphs.json').write_text(json.dumps({'snapshot_time':d['exported_at_utc'],'graphs':graphs},ensure_ascii=False,indent=2),encoding='utf-8')
