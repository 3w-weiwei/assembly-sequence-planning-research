from pathlib import Path
import json,xml.etree.ElementTree as ET
from PIL import Image
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parent.parent;OUT=ROOT/'锂电池装配序列图_表9';TMP=ROOT/'.codex-battery-sequence'
audit=json.loads((OUT/'数据核查记录.json').read_text(encoding='utf-8'))
plan_steps=json.loads((TMP/'plan_steps_raw.json').read_text(encoding='utf-8'))
for s,raw in zip(audit['steps'],plan_steps):
 assert s['id']==raw['step_id'] and s['new_ids']==raw['parts']
 code='E-KG-P'+s['source'][1:].zfill(2)
 assert code in raw['data_evidence_ids'],(s['id'],code)
 assert s['geometry_status']=='NotTriggered'
assert [s['cumulative_count'] for s in audit['steps']]==[11,13,15,17,18,19]
assert [len(s['new_ids']) for s in audit['steps']]==[11,2,2,2,1,1]
assert audit['steps'][1]['source']==audit['steps'][2]['source']=='P5'
assert audit['knowledge_gap_count']==7
svg=ET.parse(OUT/'锂电池模组_结构化候选装配结果.svg').getroot();ns='{http://www.w3.org/2000/svg}'
groups=[g for g in svg.iter(ns+'g') if 'data-precedence' in g.attrib]
assert len(groups)==5 and [g.attrib['data-precedence'] for g in groups]==[f'S{i}-S{i+1}' for i in range(1,6)]
assert all(g.attrib['data-strength']=='hard' for g in groups)
stages=[g for g in svg.iter(ns+'g') if g.attrib.get('id','').startswith('stage-S')]
assert len(stages)==6
for i,(g,s) in enumerate(zip(stages,audit['steps']),1):
 assert g.attrib['data-new-part-ids'].split()==s['new_ids']
 assert int(g.attrib['data-cumulative-instances'])==s['cumulative_count']
texts=[t.text for t in svg.iter(ns+'text')]
assert all(s['object']+'｜'+s['primitive'] in texts for s in audit['steps'])
assert not any('Accepted' in t or '过盈' in t or '最优' in t for t in texts)
assert 'GeoGate：NotTriggered' in texts
assert len(PdfReader(OUT/'锂电池模组_结构化候选装配结果.pdf').pages)==1
image=Image.open(OUT/'锂电池模组_结构化候选装配结果_600dpi.png')
assert image.width>=8000 and abs(image.info['dpi'][0]-600)<.1
print(json.dumps({'steps':6,'instances':19,'hard_edges':5,'source_refs_verified':True,'P5_split_verified':True,'geometry_status':'NotTriggered','svg_text_editable':True,'png_pixels':image.size,'dpi':image.info['dpi'],'forbidden_claims_present':False},ensure_ascii=True))
