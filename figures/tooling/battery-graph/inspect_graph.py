from pathlib import Path
import json
from collections import Counter
BASE=Path(__file__).resolve().parent
d=json.loads((BASE/'neo4j_readonly_snapshot.json').read_text(encoding='utf-8'))
ns={n['id']:n for n in d['nodes']}
def label(n):
 if 'Source' in n['labels']:return 'Source'
 return n['props'].get('ontology_label') or next(l for l in n['labels'] if l!='KGNode')
def name(n):
 p=n['props'];return p.get('name') or p.get('component_name') or p.get('source_type') or p.get('uid')
print('PRIMARY LABEL COUNTS',Counter(label(n) for n in d['nodes']))
for typ in ['Product','Assembly','Part','Step','Action','Equipment']:
 print('\nTYPE',typ)
 for n in d['nodes']:
  if label(n)!=typ:continue
  pp={k:v for k,v in n['props'].items() if k in ['uid','name','step_no','entry','parent_path','bbox_size','topo_face_count']}
  print(n['id'].split(':')[-1],json.dumps(pp,ensure_ascii=False))
for typ in ['HAS_COMPONENT','HAS_ASSEMBLY','PRECEDES','HAS_ACTION','USES_TOOL','HAS_VISUAL_EVIDENCE']:
 print('\nEDGES',typ)
 for e in d['edges']:
  if e['type']==typ:print(e['source'].split(':')[-1],str(name(ns[e['source']]))[:65],'=>',e['target'].split(':')[-1],str(name(ns[e['target']]))[:65])
print('\nPROVENANCE EXAMPLE')
for n in d['nodes']:
 if label(n)=='TraceableTriple' and n['props'].get('head_uid')=='battery_process_step_09' and n['props'].get('relation')=='HAS_VISUAL_EVIDENCE':
  print(json.dumps(n,ensure_ascii=False))
  for e in d['edges']:
   if e['source']==n['id']:print(e['type'],e['target'].split(':')[-1],json.dumps(ns[e['target']],ensure_ascii=False)[:900])
