from pathlib import Path
import json,hashlib
import numpy as np

ROOT=Path(__file__).resolve().parent.parent
TMP=ROOT/'.codex-battery-sequence'
OUT=ROOT/'锂电池装配序列图_表9'
VIEWER=Path('D:/0Learn/myself/paper/code/only_viewer/project-data/3f85f5b4-84d2-4670-b598-0e143402fcb2')
STEP=ROOT/'案例原始资料/02锂电池-产线组装资料/zongzhuang.STEP'
PLAN=ROOT/'案例研究工作区/08_两案例完整流程资料/案例二_原始资料/B01_battery_complete_plan.json'
EVIDENCE=ROOT/'案例研究工作区/07_锂电池执行轨迹/证据快照/cad_evidence.json'
d=json.loads((VIEWER/'assembly.json').read_text(encoding='utf-8'))
plan=json.loads(PLAN.read_text(encoding='utf-8'))
evidence=json.loads(EVIDENCE.read_text(encoding='utf-8'))
h=hashlib.sha256(STEP.read_bytes()).hexdigest()
assert h==hashlib.sha256((VIEWER/'source.step').read_bytes()).hexdigest()=='131ec2b6b905e78949f0533cc6f819cfed259f00d5feadc583ac1684a7f5cc8e'
groups=[list(range(3,14)),[14,15],[16,17],[18,19],[20],[21]]
parts={n['id']:n for n in d['nodes'] if n['kind']=='part'}
assert len(parts)==len(d['meshes'])==19
meshes={m['nodeId']:m for m in d['meshes']}
checks=[]
for pid,p in parts.items():
 m=meshes[pid];v=np.asarray(m['attributes']['position']).reshape(-1,3)
 lo=v.min(axis=0);hi=v.max(axis=0)
 reflo=np.array([p['bbox']['min'][k] for k in ('x','y','z')]);refhi=np.array([p['bbox']['max'][k] for k in ('x','y','z')])
 err=max(float(abs(lo-reflo).max()),float(abs(hi-refhi).max()))
 assert err<.001,(pid,err)
 checks.append({'id':pid,'name':p['name'],'bbox_error_mm':err,'triangles':len(m['index'])//3})
specs=[('电芯实例组','顺序堆叠',4),('绝缘板','定位/贴合',5),('端板','定位/贴合',5),('侧板','贴合并焊接',6),('底板','压合组装',9),('线束隔离板','定位并激光焊接',10)]
steps=[];covered=[]
for i,(group,(name,prim,source)) in enumerate(zip(groups,specs),1):
 ids=[f'node-{n}' for n in group];covered+=ids
 steps.append({'id':f'S{i}','object':name,'primitive':prim,'source':f'P{source}','new_ids':ids,'visible_ids':list(covered),'cumulative_count':len(covered),'geometry_status':'NotTriggered'})
assert len(set(covered))==len(covered)==19
edges=[{'from':e['source'],'to':e['target'],'strength':e['constraint_strength'],'rationale':e['rationale'],'evidence_ids':e['evidence_ids']} for e in plan['constraint_dag']['edges']]
assert [(e['from'],e['to']) for e in edges]==[(f'S{i}',f'S{i+1}') for i in range(1,6)]
assert all(e['strength']=='hard' for e in edges)
sequence=plan['sequence_steps']
assert len(sequence)==6
(TMP/'plan_steps_raw.json').write_text(json.dumps(sequence,ensure_ascii=False,indent=2),encoding='utf-8')
audit={'step_sha256':h,'viewer_step_identical':True,'part_count':19,'mesh_count':19,'triangle_count':d['stats']['triangleCount'],'groups':groups,'steps':steps,'edges':edges,'instance_checks':checks,'geometry_source':str(VIEWER/'assembly.json'),'plan_source':str(PLAN),'source_processes':[4,5,5,6,9,10],'knowledge_gap_count':len(plan['knowledge_gaps']),'geometry_checks_run':False,'camera_policy':'same orthographic view, up=-Y, same camera and scale for all 6 stages','render_scope':'native STEP-derived triangulation, unchanged completed occurrence positions'}
(TMP/'cad_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
(TMP/'render_data.json').write_text(json.dumps({'meshes':[{'id':pid,'position':meshes[pid]['attributes']['position'],'normal':meshes[pid]['attributes']['normal'],'index':meshes[pid]['index']} for pid in parts],'steps':steps,'bounds':d['bounds']},separators=(',',':')),encoding='utf-8')
print(json.dumps({'verified_instances':19,'step_hash':h,'cumulative':[s['cumulative_count'] for s in steps],'max_bbox_error_mm':max(c['bbox_error_mm'] for c in checks)},ensure_ascii=True))
