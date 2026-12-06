from pathlib import Path
from urllib.request import Request, urlopen
import base64, json, re
from collections import Counter
from datetime import datetime, timezone

BASE=Path(__file__).resolve().parent
cfg={}
for line in Path('D:/0Learn/myself/paper/code/harness/.env').read_text(encoding='utf-8-sig').splitlines():
 if line.startswith('NEO4J_') and '=' in line:
  k,v=line.split('=',1);cfg[k.strip()]=v.strip().strip('"').strip("'")
user=cfg.get('NEO4J_USERNAME',cfg.get('NEO4J_USER','neo4j'))
auth=base64.b64encode((user+':'+cfg['NEO4J_PASSWORD']).encode()).decode()
db=cfg.get('NEO4J_DATABASE','neo4j')
def query(statement):
 if re.search(r'\b(CREATE|MERGE|DELETE|SET|REMOVE|DROP|LOAD)\b',statement,re.I):raise ValueError('Read-only export')
 req=Request('http://127.0.0.1:7474/db/'+db+'/query/v2',data=json.dumps({'statement':statement,'accessMode':'Read'}).encode(),headers={'Authorization':'Basic '+auth,'Content-Type':'application/json','Accept':'application/json'})
 with urlopen(req,timeout=90) as r:data=json.load(r)
 if data.get('errors'):raise RuntimeError(str(data['errors']))
 return [dict(zip(data['data']['fields'],row)) for row in data['data']['values']]
nodes=query('MATCH (n) RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS props')
edges=query('MATCH (a)-[r]->(b) RETURN elementId(r) AS id, elementId(a) AS source, elementId(b) AS target, type(r) AS type, properties(r) AS props')
data={'database':db,'exported_at_utc':datetime.now(timezone.utc).isoformat(),'nodes':nodes,'edges':edges}
(BASE/'neo4j_readonly_snapshot.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
labels=Counter(l for n in nodes for l in n['labels']);rels=Counter(e['type'] for e in edges)
summary={'database':db,'nodes':len(nodes),'relationships':len(edges),'labels':dict(labels),'relationship_types':dict(rels)}
(BASE/'graph_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=True,indent=2))
for label in labels:
 print('LABEL',label)
 for n in [n for n in nodes if label in n['labels']][:6]:
  props={k:(str(v)[:260] if isinstance(v,(str,list)) else v) for k,v in n['props'].items() if k not in ['embedding','text','text_excerpt','description']}
  print(json.dumps({'id':n['id'],'props':props},ensure_ascii=True))
