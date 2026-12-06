from pathlib import Path
from collections import defaultdict,Counter
import json,math,html,re
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'案例插图_虎钳知识图谱/完整全局图'
OUT.mkdir(exist_ok=True)
data=json.loads((ROOT/'.codex-kg-layout/full_d3_layout.json').read_text(encoding='utf-8'))
nodes=data['nodes'];edges=data['edges'];ns={n['id']:n for n in nodes}
W,H=data['width'],data['height']
scale=420/W*72/25.4
FONT='C:/Windows/Fonts/simhei.ttf'
pdfmetrics.registerFont(TTFont('GraphCN',FONT))
pdfmetrics.registerFont(TTFont('GraphArial','C:/Windows/Fonts/arial.ttf'))
c=canvas.Canvas(str(OUT/'虎钳知识图谱_完整全局图.pdf'),pagesize=(W*scale,H*scale),pageCompression=1)
c.setTitle('虎钳知识图谱完整全局图');c.scale(scale,scale)
sv=[f'<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="{420*H/W:.4f}mm" viewBox="0 0 {W:.4f} {H:.4f}">',
 f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
 '<style>text{font-family:Arial,"Microsoft YaHei",SimHei,sans-serif}</style>']
palette={
 'Face':('#A5C65C','#819E44'),'Part':('#54CEBE','#34A99C'),
 'Assembly':('#FDA76D','#D58346'),'Product':('#FDA76D','#D58346'),
 'Image':('#CDAEF1','#A78ACB'),'Parameter':('#FFD575','#D4AC4D'),
 'JointType':('#F7D9A0','#C7AC78'),'Doc':('#F99595','#CF7272'),
 'Chunk':('#B8A5E1','#9281B8'),'Step':('#F2D15C','#C4A943'),
 'Action':('#E5A1C8','#BE7BA4'),'Equipment':('#9AC8E8','#74A1C1'),
 'OpenEntity':('#68BDF6','#4C96C5'),'OpenClaim':('#FB95AF','#D0728C'),
 'StepComponent':('#A8DFD9','#7EB9B2'),'StepFile':('#B8CEEA','#90A9C7'),
 'OntologyClass':('#C5CBD3','#9DA5B0'),'OntologyRelation':('#C5CBD3','#9DA5B0'),
}
def txt(x,y,text,size,color='#31363B',anchor='middle'):
 font='GraphArial' if text.isascii() else 'GraphCN'
 c.setFillColor(color);c.setFont(font,size)
 if anchor=='middle':c.drawCentredString(x,H-y,text)
 else:c.drawString(x,H-y,text)
 return f'<text x="{x:.3f}" y="{y:.3f}" text-anchor="{anchor}" font-size="{size:.3f}" fill="{color}">{html.escape(text)}</text>'
def relationship_caption(x,y,text,angle,size=5.2):
 while angle>90:angle-=180
 while angle<-90:angle+=180
 tw=pdfmetrics.stringWidth(text,'GraphArial',size)
 c.saveState();c.translate(x,H-y);c.rotate(-angle)
 c.setFillColor('#FFFFFF');c.rect(-tw/2-1.5,-1,tw+3,size+1.4,fill=1,stroke=0)
 c.setFillColor('#737D86');c.setFont('GraphArial',size);c.drawCentredString(0,0,text);c.restoreState()
 return f'<g transform="rotate({angle:.3f} {x:.3f} {y:.3f})"><rect x="{x-tw/2-1.5:.3f}" y="{y-size-.4:.3f}" width="{tw+3:.3f}" height="{size+1.4:.3f}" fill="white"/><text x="{x:.3f}" y="{y:.3f}" text-anchor="middle" font-size="{size}" fill="#737D86">{html.escape(text)}</text></g>'
def arrow(tip,vec,length,width,color):
 dx,dy=vec;d=math.hypot(dx,dy)
 if d<1e-8:return ''
 ux,uy=dx/d,dy/d
 pts=[tip,(tip[0]-length*ux+width*uy,tip[1]-length*uy-width*ux),(tip[0]-length*ux-width*uy,tip[1]-length*uy+width*ux)]
 p=c.beginPath();p.moveTo(pts[0][0],H-pts[0][1])
 for x,y in pts[1:]:p.lineTo(x,H-y)
 p.close();c.setFillColor(color);c.drawPath(p,fill=1,stroke=0)
 return '<polygon points="'+' '.join(f'{x:.3f},{y:.3f}' for x,y in pts)+f'" fill="{color}"/>'

parallel=defaultdict(list)
for e in edges:parallel[tuple(sorted([e['source'],e['target']]))].append(e)
slots={}
for key,es in parallel.items():
 for i,e in enumerate(sorted(es,key=lambda e:e['id'])):slots[e['id']]=i-(len(es)-1)/2

sv.append('<g id="relationships">')
for e in edges:
 a,b=ns[e['source']],ns[e['target']]
 ax,ay,bx,by=a['x'],a['y'],b['x'],b['y']
 face=e['type']=='HAS_FACE';col='#BCC3C9' if face else '#9CA6B0'
 width=.34 if face else .9
 c.setStrokeColor(col);c.setLineWidth(width)
 p=c.beginPath()
 if a['id']==b['id']:
  r=a['radius'];s=(ax-r*.65,ay-r*.75);end=(ax+r*.65,ay-r*.75)
  c1=(ax-r*2.5,ay-r*3.4);c2=(ax+r*2.5,ay-r*3.4)
  p.moveTo(s[0],H-s[1]);p.curveTo(c1[0],H-c1[1],c2[0],H-c2[1],end[0],H-end[1])
  path=f'M{s[0]:.3f},{s[1]:.3f} C{c1[0]:.3f},{c1[1]:.3f} {c2[0]:.3f},{c2[1]:.3f} {end[0]:.3f},{end[1]:.3f}'
  tangent=(end[0]-c2[0],end[1]-c2[1]);mid=(ax,ay-r*2.5)
 else:
  dx,dy=bx-ax,by-ay;dist=math.hypot(dx,dy) or 1;ux,uy=dx/dist,dy/dist
  offset=slots[e['id']]*13
  if e['source']>e['target']:offset=-offset
  control=((ax+bx)/2-uy*offset,(ay+by)/2+ux*offset)
  u1=(control[0]-ax,control[1]-ay);l1=math.hypot(*u1) or 1
  u2=(bx-control[0],by-control[1]);l2=math.hypot(*u2) or 1
  s=(ax+u1[0]/l1*(a['radius']+.5),ay+u1[1]/l1*(a['radius']+.5))
  end=(bx-u2[0]/l2*(b['radius']+.5),by-u2[1]/l2*(b['radius']+.5))
  p.moveTo(s[0],H-s[1])
  q1=(s[0]+2/3*(control[0]-s[0]),s[1]+2/3*(control[1]-s[1]))
  q2=(end[0]+2/3*(control[0]-end[0]),end[1]+2/3*(control[1]-end[1]))
  p.curveTo(q1[0],H-q1[1],q2[0],H-q2[1],end[0],H-end[1])
  path=f'M{s[0]:.3f},{s[1]:.3f} Q{control[0]:.3f},{control[1]:.3f} {end[0]:.3f},{end[1]:.3f}'
  tangent=(end[0]-control[0],end[1]-control[1]);mid=(.25*s[0]+.5*control[0]+.25*end[0],.25*s[1]+.5*control[1]+.25*end[1])
 c.drawPath(p)
 sv.append(f'<g class="relationship" data-id="{html.escape(e["id"])}" data-type="{e["type"]}" data-source="{html.escape(e["source"])}" data-target="{html.escape(e["target"])}"><path d="{path}" stroke="{col}" stroke-width="{width}" fill="none"/>')
 sv.append(arrow(end,tangent,2.5 if face else 4.1,1.0 if face else 1.7,col))
 if not face:
  available=math.hypot(end[0]-s[0],end[1]-s[1])
  needed=pdfmetrics.stringWidth(e['type'],'GraphArial',5.2)+8
  if available>needed or a['id']==b['id']:
   ang=0 if a['id']==b['id'] else math.degrees(math.atan2(end[1]-s[1],end[0]-s[0]))
   sv.append(relationship_caption(mid[0],mid[1]-1,e['type'],ang))
 sv.append('</g>')
sv.append('</g><g id="nodes">')

def caption(n):
 p=n['props'];label=n['labels'][0]
 if label=='Face':return []
 value=p.get('name') or p.get('component_name') or p.get('file_name') or p.get('image_id') or p.get('title')
 if not value:
  if label=='OpenClaim':value=p.get('predicate_text','OpenClaim')
  elif label=='Chunk':value='Chunk '+str(p.get('page',''))
  elif label=='Doc':value='Doc'
  else:value=label
 value=str(value).replace('\\','/').split('/')[-1]
 value=re.sub(r'\.(?:png|jpg|pdf|step)$','',value,flags=re.I)
 if value.isascii():
  if len(value)>23:value=value[:22]+'…'
  chunks=re.findall('.{1,10}',value)
 else:
  if len(value)>10:value=value[:9]+'…'
  chunks=re.findall('.{1,5}',value)
 return chunks[:3]

for n in nodes:
 x,y,r=n['x'],n['y'],n['radius'];label=n['labels'][0]
 fill,stroke=palette[label]
 c.setFillColor(fill);c.setStrokeColor(stroke);c.setLineWidth(.65 if label=='Face' else .9)
 c.circle(x,H-y,r,fill=1,stroke=1)
 sv.append(f'<g class="node" data-id="{html.escape(n["id"])}" data-label="{label}"><circle cx="{x:.3f}" cy="{y:.3f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{.65 if label=="Face" else .9}"/>')
 lines=caption(n)
 if lines:
  size=5.0 if label.startswith('Ontology') else (10 if label in ['Assembly','Product','Part'] else 8.4)
  maxlen=max(len(s) if not s.isascii() else len(s)*.58 for s in lines)
  size=min(size,(r*1.6)/maxlen)
  start=y-(len(lines)-1)*size*.57+size*.33
  for i,t in enumerate(lines):sv.append(txt(x,start+i*size*1.14,t,size))
 sv.append('</g>')
sv.append('</g></svg>')
c.showPage();c.save()
svg_path=OUT/'虎钳知识图谱_完整全局图.svg'
svg_path.write_text('\n'.join(sv),encoding='utf-8')

# Confirm all snapshot records are present, including isolated nodes and self-loops.
import xml.etree.ElementTree as ET
root=ET.fromstring(svg_path.read_text(encoding='utf-8'))
shown_nodes=[el.attrib['data-id'] for el in root.iter() if el.attrib.get('class')=='node']
shown_edges=[el.attrib['data-id'] for el in root.iter() if el.attrib.get('class')=='relationship']
assert len(shown_nodes)==len(nodes) and set(shown_nodes)==set(ns)
assert len(shown_edges)==len(edges) and set(shown_edges)=={e['id'] for e in edges}
audit={'nodes':len(nodes),'relationships':len(edges),'all_nodes_included':True,'all_relationships_included':True,
 'isolated_nodes_included':sum(1 for count in data['layout']['components'] if count==1),
 'self_loops_included':sum(e['source']==e['target'] for e in edges),'labels':dict(Counter(n['labels'][0] for n in nodes)),
 'layout':data['layout'],'read_only_snapshot_time':data['exported_at_utc'],
 'style':'Neo4j-like circles, label colors, relationship arrows; standalone static SVG/PDF; no interaction.',
 'caption_policy':'Face leaves use circles without repeated captions at global scale; all other captions are fitted within node circles.'}
(OUT/'全量核对.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'说明.txt').write_text('静态完整全局图。\n全部2136个节点及2249条关系均已绘制，包括45个无连接节点和2条自环。\nNeo4j风格圆形节点、按节点标签配色、关系箭头及非Face关系类型标注。\n布局使用D3.js v7.9.0力导向计算。Face节点全部保留，全局尺度下省略Face重复文字。\n数据只读，未修改Neo4j数据库。SVG和PDF保留全部节点、关系线与文字，可用于后续编辑。\n',encoding='utf-8')
print(json.dumps({'nodes':len(nodes),'relationships':len(edges),'svg':str(svg_path),'width':W,'height':H},ensure_ascii=True))
