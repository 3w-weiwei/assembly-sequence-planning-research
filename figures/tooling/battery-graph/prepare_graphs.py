from pathlib import Path
from collections import Counter
import json,math,re
BASE=Path(__file__).resolve().parent
d=json.loads((BASE/'neo4j_readonly_snapshot.json').read_text(encoding='utf-8'))
def primary(n):
 if 'Source' in n['labels']:return 'Source'
 return n['props'].get('ontology_label') or next(l for l in n['labels'] if l!='KGNode')
for n in d['nodes']:
 n['db_labels']=n['labels'][:];p=primary(n);n['labels']=[p]+[l for l in n['labels'] if l!=p]
ns={n['id']:n for n in d['nodes']};by={n['id'].split(':')[-1]:n for n in d['nodes']}
short=lambda ident:ident.split(':')[-1]
def step(number):return next(n for n in d['nodes'] if n['props'].get('uid')==f'battery_process_step_{number:02d}')
def out(n,typ):return [ns[e['target']] for e in d['edges'] if e['source']==n['id'] and e['type']==typ]
def pick(typ,name):return next(n for n in d['nodes'] if n['labels'][0]==typ and n['props'].get('name')==name)
hier=[n for n in d['nodes'] if n['labels'][0] in ['Product','Assembly','Part']]
macro=[pick('Doc','锂电池模组自动化装配产线工艺流程')]+[step(i) for i in range(1,13)]
macro += [pick('Equipment',name) for name in ['六轴上料机器人','三轴直角坐标机器人','六轴协作机器人','六轴焊接机器人','底板组装压合装置','激光焊接机器人','EOL测试装置']]
tasks=[step(i) for i in [4,5,6,9,10]]
tasks += [pick('Action',name) for name in ['堆叠','清洗','涂胶','夹紧','焊接','压合','视觉定位']]
tasks += [pick('Equipment',name) for name in ['六轴协作机器人','六轴堆叠机器人','六轴焊接机器人','底板组装压合装置','激光焊接机器人']]
tasks += [out(step(i),'HAS_VISUAL_EVIDENCE')[0] for i in [6,9,10]]
proof=[]
for i in [8,9,10,11]:
 s=step(i);im=out(s,'HAS_VISUAL_EVIDENCE')[0]
 chunk=next(n for n in out(s,'FROM_SOURCE') if n['props'].get('source_type')=='document_chunk')
 tri=next(n for n in d['nodes'] if n['labels'][0]=='TraceableTriple' and n['props'].get('head_uid')==s['props']['uid'] and n['props'].get('relation')=='HAS_VISUAL_EVIDENCE')
 src=next(n for n in out(tri,'FROM_SOURCE') if n['props'].get('source_type')=='image')
 proof += [s,chunk,im,tri,src]
spec=[
 ('01_装配层次与部件实例','装配层次与部件实例',hier,{'HAS_ASSEMBLY','HAS_COMPONENT'}),
 ('02_产线工序与设备','产线工序与设备',macro,{'HAS_STEP','PRECEDES','USES_TOOL'}),
 ('03_关键装配任务与动作','关键装配任务与动作',tasks,{'PRECEDES','HAS_ACTION','USES_TOOL','HAS_VISUAL_EVIDENCE'}),
 ('04_工位图与来源追溯','工位图与来源追溯',proof,{'PRECEDES','HAS_VISUAL_EVIDENCE','FROM_SOURCE','TRIPLE_HEAD','TRIPLE_TAIL'}),
]
graphs=[]
for slug,title,sel,types in spec:
 ids={n['id'] for n in sel};assert len(ids)==len(sel)
 es=[e for e in d['edges'] if e['type'] in types and e['source'] in ids and e['target'] in ids]
 adj={ident:set() for ident in ids}
 for e in es:adj[e['source']].add(e['target']);adj[e['target']].add(e['source'])
 seen={sel[0]['id']};todo=list(seen)
 while todo:
  for ident in adj[todo.pop()]-seen:seen.add(ident);todo.append(ident)
 assert seen==ids,(slug,'disconnected',ids-seen)
 graphs.append({'slug':slug,'title':title,'nodes':sel,'edges':es})
 print(slug,len(sel),len(es))

# Use original CAD instance names; do not infer part identities from misleading names.
aliases={}
for n in d['nodes']:
 p=n['props'];label=n['labels'][0];k=short(n['id']);role=label
 if label=='Part':
  name=str(p.get('name','Part')).split('/')[-1]
  match=re.match(r'(.+?)(#\d+)?$',name);stem=match.group(1);suffix=match.group(2) or ''
  lines=re.findall('.{1,7}',stem)
  if suffix:
   if len(lines[-1]+suffix)<=8:lines[-1]+=suffix
   else:lines.append(suffix)
  role='CAD Part'
 elif label=='Product':lines=['锂电池模组'];role='Product'
 elif label=='Assembly':lines=['模组总装'] if p.get('name')=='zongzhuang' else ['电芯子装配']
 elif label=='Doc':lines=['产线工艺','流程文档']
 elif label=='Step':
  text=p['name'];custom={'电芯等离子清洗':['电芯等离子','清洗'],'端板/绝缘板堆叠':['端板/绝缘板','堆叠'],'端板与侧板焊接':['端板与侧板','焊接'],'模组低压绝缘检测':['低压绝缘','检测'],'线束隔离板组装':['线束隔离板','组装']}
  lines=custom.get(text,re.findall('.{1,5}',text));role=f'Step {p["step_no"]:02d}'
 elif label=='Source':
  typ=p.get('source_type','source');loc=p.get('locator','');match=re.search(r'(?:step|tr\[)(\d+)',loc)
  number=match.group(1) if match else ''
  if typ=='document_chunk':lines=[f'工序{number}','原文'];role='Chunk Source'
  elif typ=='image':lines=[f'工位{number}','图像来源'];role='Image Source'
  elif typ=='step_component':lines=['STEP实例','来源'];role='STEP Source'
  else:lines=[typ];role='Source'
 elif label=='TraceableTriple':lines=['图像证据','三元组'];role='Triple'
 elif label=='Image':lines=[p.get('name','工位图')]
 elif label=='StepComponent':lines=[p.get('component_name','STEP组件').split('/')[-1]]
 elif label=='Equipment':
  name=p['name'];custom={'三轴直角坐标机器人':['三轴直角','坐标机器人'],'底板组装压合装置':['底板组装','压合装置'],'六轴上料机器人':['六轴上料','机器人'],'六轴协作机器人':['六轴协作','机器人'],'六轴堆叠机器人':['六轴堆叠','机器人'],'六轴焊接机器人':['六轴焊接','机器人'],'激光焊接机器人':['激光焊接','机器人']}
  lines=custom.get(name,re.findall('.{1,5}',name))
 else:lines=re.findall('.{1,5}',str(p.get('name',label)))
 aliases[n['id']]={'lines':lines,'role':role}
(BASE/'normalized_snapshot.json').write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')
(BASE/'selected_subgraphs.json').write_text(json.dumps({'snapshot_time':d['exported_at_utc'],'graphs':graphs,'aliases':aliases},ensure_ascii=False),encoding='utf-8')

# Explicit circular layouts keep every local graph large and readable.
positions=[]
a={'26':(0,-520),'27':(0,-270),'30':(0,120)}
mainparts=[n for n in hier if n['labels'][0]=='Part' and n['props']['parent_path']=='zongzhuang']
main_goals=[(-500,-150),(-430,-330),(-280,-480),(280,-480),(430,-330),(500,-150),(-470,60),(470,60)]
for n,xy in zip(mainparts,main_goals):a[short(n['id'])]=xy
inner=[n for n in hier if n['labels'][0]=='Part' and n['props']['parent_path']!='zongzhuang']
for j,n in enumerate(inner):
 theta=math.radians(10+160*j/10);a[short(n['id'])]=(510*math.cos(theta),120+380*math.sin(theta))
positions.append(a)
b={'1768':(0,0)}
for i in range(1,13):
 theta=math.radians(-90+(i-1)*30);b[short(step(i)['id'])]=(345*math.cos(theta),345*math.sin(theta))
for name,angle in [('六轴上料机器人',-165),('三轴直角坐标机器人',-45),('六轴协作机器人',0),('六轴焊接机器人',60),('底板组装压合装置',150),('激光焊接机器人',180),('EOL测试装置',225)]:
 theta=math.radians(angle);b[short(pick('Equipment',name)['id'])]=(545*math.cos(theta),545*math.sin(theta))
positions.append(b)
c={}
for i,xy in zip([4,5,6,9,10],[(-200,-120),(0,-230),(220,-80),(30,230),(-220,130)]):c[short(step(i)['id'])]=xy
for name,xy in [('堆叠',(-290,-340)),('清洗',(-45,-5)),('涂胶',(-70,-140)),('夹紧',(430,-200)),('焊接',(90,10)),('压合',(170,440)),('视觉定位',(-430,250))]:c[short(pick('Action',name)['id'])]=xy
for name,xy in [('六轴协作机器人',(-480,-150)),('六轴堆叠机器人',(60,-520)),('六轴焊接机器人',(400,-380)),('底板组装压合装置',(420,200)),('激光焊接机器人',(-180,510))]:c[short(pick('Equipment',name)['id'])]=xy
for i,xy in [(6,(520,30)),(9,(20,520)),(10,(-510,50))]:c[short(out(step(i),'HAS_VISUAL_EVIDENCE')[0]['id'])]=xy
positions.append(c)
pp={}
slots=[((-180,-180),(-440,-70),(0,-520),(-340,-340),(-220,-510)),
       ((180,-180),(70,-440),(520,0),(340,-340),(510,-220)),
       ((180,180),(440,70),(0,520),(340,340),(220,510)),
       ((-180,180),(-70,440),(-520,0),(-340,340),(-510,220))]
for j in range(4):
 for n,xy in zip(proof[j*5:j*5+5],slots[j]):pp[short(n['id'])]=xy
positions.append(pp)
(BASE/'circular_positions.json').write_text(json.dumps(positions),encoding='utf-8')
