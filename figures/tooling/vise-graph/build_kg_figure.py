from pathlib import Path
from collections import Counter, defaultdict
import json, math, html, base64, io, hashlib
import numpy as np
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader

ROOT=Path(__file__).resolve().parent.parent
TMP=ROOT/'.codex-kg-layout'
OUT=ROOT/'案例插图_虎钳知识图谱'
OUT.mkdir(exist_ok=True)
DATA=json.loads((TMP/'neo4j_readonly_snapshot.json').read_text(encoding='utf-8'))
N={n['id'].split(':')[-1]:n for n in DATA['nodes']}
ID={n['id']:k for k,n in N.items()}
E=[dict(e,source=ID[e['source']],target=ID[e['target']]) for e in DATA['edges']]
LOOKUP=defaultdict(list)
for e in E:LOOKUP[(e['source'],e['type'],e['target'])].append(e)
SOURCE=ROOT/'案例插图_原始材料/案例一_虎钳原始材料_600dpi.png'
W,H=2400,1800
S=180/W*72/25.4
INK='#24323C';GREY='#657580';LIGHT='#D9E1E7';BLUE='#315E7E';ACCENT='#AE6944'
PAL={
 'product':('#EDF4FB','#5A83A5'),
 'face':('#F1F6E8','#82A34A'),
 'source':('#F0EDF7','#8C77AA'),
 'parameter':('#FCF1DF','#B99547'),
 'process':('#E8F4F1','#5A978B'),
 'open':('#F9ECE8','#B57864'),
 'ontology':('#F4F4F4','#A5ABB0'),
}
def category(n):
 l=set(n['labels'])
 if l&{'OntologyClass','OntologyRelation'}:return 'ontology'
 if 'Face' in l:return 'face'
 if l&{'Doc','Chunk','Image','StepFile','StepComponent'}:return 'source'
 if l&{'Parameter','JointType'}:return 'parameter'
 if l&{'Action','Equipment','Step'}:return 'process'
 if l&{'OpenClaim','OpenEntity'}:return 'open'
 return 'product'

pdfmetrics.registerFont(TTFont('CN','C:/Windows/Fonts/simhei.ttf'))
pdfmetrics.registerFont(TTFont('AR','C:/Windows/Fonts/arial.ttf'))
pdfmetrics.registerFont(TTFont('AB','C:/Windows/Fonts/arialbd.ttf'))

class Drawing:
 def __init__(self,name):
  self.name=name;self.spec={'nodes':[],'edges':[],'images':[]}
  self.c=canvas.Canvas(str(OUT/(name+'.pdf')),pagesize=(W*S,H*S))
  self.c.setTitle('机用虎钳原始案例与可追溯知识图谱');self.c.scale(S,S)
  self.svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="180mm" height="135mm" viewBox="0 0 {W} {H}"><rect width="2400" height="1800" fill="white"/>']
 def text(self,x,y,t,size=32,color=INK,anchor='start',bold=False):
  font=('AB' if bold else 'AR') if t.isascii() else 'CN'
  self.c.setFillColor(color);self.c.setFont(font,size)
  {'start':self.c.drawString,'middle':self.c.drawCentredString,'end':self.c.drawRightString}[anchor](x,H-y,t)
  self.svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="Arial,Microsoft YaHei,SimHei,sans-serif" font-size="{size}" font-weight="{600 if bold else 400}" text-anchor="{anchor}">{html.escape(t)}</text>')
 def rect(self,x,y,w,h,fill=None,stroke=LIGHT,width=1.6,r=0):
  self.c.setLineWidth(width);self.c.setStrokeColor(stroke or '#FFFFFF')
  if fill:self.c.setFillColor(fill)
  if r:self.c.roundRect(x,H-y-h,w,h,r,fill=bool(fill),stroke=bool(stroke))
  else:self.c.rect(x,H-y-h,w,h,fill=bool(fill),stroke=bool(stroke))
  self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill or "none"}" stroke="{stroke or "none"}" stroke-width="{width}"/>')
 def line(self,pts,color=GREY,width=2,dash=None,arrow=False):
  self.c.setLineWidth(width);self.c.setStrokeColor(color);self.c.setDash(dash or [])
  p=self.c.beginPath();p.moveTo(pts[0][0],H-pts[0][1])
  for x,y in pts[1:]:p.lineTo(x,H-y)
  self.c.drawPath(p);self.c.setDash([])
  ds=f' stroke-dasharray="{",".join(map(str,dash))}"' if dash else ''
  self.svg.append(f'<polyline points="{" ".join(f"{x:.2f},{y:.2f}" for x,y in pts)}" fill="none" stroke="{color}" stroke-width="{width}"{ds}/>' )
  if arrow:self.arrow(pts[-2],pts[-1],color)
 def arrow(self,a,b,color=GREY):
  dx=b[0]-a[0];dy=b[1]-a[1];d=math.hypot(dx,dy);ux,uy=dx/d,dy/d
  pts=[b,(b[0]-12*ux+4.8*uy,b[1]-12*uy-4.8*ux),(b[0]-12*ux-4.8*uy,b[1]-12*uy+4.8*ux)]
  p=self.c.beginPath();p.moveTo(pts[0][0],H-pts[0][1])
  for x,y in pts[1:]:p.lineTo(x,H-y)
  p.close();self.c.setFillColor(color);self.c.drawPath(p,fill=1,stroke=0)
  self.svg.append(f'<polygon points="{" ".join(f"{x},{y}" for x,y in pts)}" fill="{color}"/>')
 def circle(self,x,y,r,fill,stroke=None,width=1):
  self.c.setFillColor(fill);self.c.setStrokeColor(stroke or fill);self.c.setLineWidth(width)
  self.c.circle(x,H-y,r,fill=1,stroke=bool(stroke))
  self.svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{fill}" stroke="{stroke or "none"}" stroke-width="{width}"/>')
 def image(self,path,x,y,w,h,crop=None,border=False):
  im=Image.open(path).convert('RGB')
  if crop:im=im.crop(crop)
  iw,ih=im.size;z=min(w/iw,h/ih);dw,dh=iw*z,ih*z;xx=x+(w-dw)/2;yy=y+(h-dh)/2
  self.c.drawImage(ImageReader(im),xx,H-yy-dh,dw,dh)
  b=io.BytesIO();im.save(b,format='PNG')
  self.svg.append(f'<image x="{xx}" y="{yy}" width="{dw}" height="{dh}" href="data:image/png;base64,{base64.b64encode(b.getvalue()).decode()}"/>')
  if border:self.rect(xx,yy,dw,dh)
  self.spec['images'].append({'source':str(path),'crop_px':crop,'position':[xx,yy,dw,dh]})
  return xx,yy,dw,dh
 def legacy(self,x,y,w,h,logical_crop=None,border=False):
  crop=None
  if logical_crop:
   iw,ih=Image.open(SOURCE).size
   x0,y0,x1,y1=logical_crop;crop=tuple(round(v*z) for v,z in zip((x0,y0,x1,y1),(iw/1800,ih/1640,iw/1800,ih/1640)))
  return self.image(SOURCE,x,y,w,h,crop,border)
 def heading(self,x,y,t):self.text(x,y,t,35,BLUE,bold=True)
 def label(self,x,y,t,size=29,color=GREY):
  font='AR' if t.isascii() else 'CN';tw=pdfmetrics.stringWidth(t,font,size)
  self.rect(x-tw/2-7,y-size+2,tw+14,size+7,'#FFFFFF',None)
  self.text(x,y,t,size,color,'middle')
 def node(self,k,x,y,alias,tag=None,attrs=None,w=248,h=112):
  n=N[k];tag=tag or n['labels'][0];fill,stroke=PAL[category(n)]
  self.rect(x-w/2,y-h/2,w,h,fill,stroke,2.2,16)
  self.text(x,y-h/2+32,tag,26,stroke,'middle')
  lines=alias if isinstance(alias,list) else [alias]
  for i,t in enumerate(lines):self.text(x,y+(14 if len(lines)==1 else -1)+i*36,t,34,INK,'middle')
  for i,t in enumerate(attrs or []):self.text(x,y+h/2+37+i*34,t,28,GREY,'middle')
  self.spec['nodes'].append({'id':n['id'],'alias':alias,'tag_display':tag,'position':[x,y,w,h],'properties':n['props']})
 def edge(self,a,t,b,pts,label_at,desc=None,dash=None):
  es=LOOKUP.get((a,t,b))
  if not es:raise ValueError(f'Nonexistent edge: {a} {t} {b}')
  self.line(pts,GREY,2.4,dash,True)
  if label_at:self.label(*label_at,t)
  if desc:self.text(label_at[0],label_at[1]-38,desc,28,GREY,'middle')
  self.spec['edges'].append({'source':N[a]['id'],'target':N[b]['id'],'type':t,'relationship_ids':[e['id'] for e in es]})
 def save(self):
  self.c.showPage();self.c.save();self.svg.append('</svg>')
  (OUT/(self.name+'.svg')).write_text('\n'.join(self.svg),encoding='utf-8')
  (TMP/(self.name+'_editable_layout.json')).write_text(json.dumps(self.spec,ensure_ascii=False,indent=2),encoding='utf-8')

def global_positions():
 # Lay out every node and edge; keep face leaves attached to their actual parent.
 face_parents=defaultdict(list)
 for e in E:
  if e['type']=='HAS_FACE':face_parents[e['source']].append(e['target'])
 anchors={'193':(250,260),'993':(770,260),'2327':(510,560),'80':(300,650),'145':(710,650),
  '931':(130,740),'962':(260,800),'1731':(820,780),'1762':(960,730),'1793':(690,870),
  '1826':(480,830),'1909':(350,940),'1918':(530,990),'1931':(700,980),'1940':(830,950)}
 core=[k for k,n in N.items() if 'Face' not in n['labels'] and category(n)!='ontology']
 ix={k:i for i,k in enumerate(core)};rng=np.random.default_rng(41)
 xy=np.column_stack((rng.uniform(160,850,len(core)),rng.uniform(1000,1280,len(core))))
 for k,v in anchors.items():xy[ix[k]]=v
 ed=[(ix[e['source']],ix[e['target']]) for e in E if e['source'] in ix and e['target'] in ix and e['source']!=e['target']]
 ai=np.array([a for a,b in ed]);bi=np.array([b for a,b in ed]);fixed=np.array([ix[k] for k in anchors])
 for it in range(260):
  diff=xy[:,None,:]-xy[None,:,:];dist2=np.sum(diff*diff,axis=2)+90
  f=np.sum(diff*(2200/dist2)[:,:,None],axis=1)
  delta=xy[bi]-xy[ai];dist=np.sqrt(np.sum(delta*delta,axis=1))+1e-6
  spring=delta*((dist-95)/dist*0.028)[:,None]
  np.add.at(f,ai,spring);np.add.at(f,bi,-spring)
  f+=(np.array([510,1110])-xy)*0.008
  f[fixed]=0;norm=np.sqrt((f*f).sum(axis=1))+1e-8
  xy+=f*np.minimum(1,8/norm)[:,None]
  free=[i for i in range(len(core)) if i not in fixed]
  xy[free,0]=np.clip(xy[free,0],20,1020);xy[free,1]=np.clip(xy[free,1],700,1280)
 pos={k:tuple(xy[ix[k]]) for k in core}
 for k,children in face_parents.items():
  cx,cy=pos[k];r=7.5*math.sqrt(len(children))
  for i,ch in enumerate(sorted(children,key=int)):
   theta=i*math.pi*(3-math.sqrt(5));rad=r*math.sqrt((i+0.5)/len(children))
   pos[ch]=(cx+rad*math.cos(theta),cy+rad*math.sin(theta))
 isolated=[k for k,n in N.items() if category(n)=='ontology']
 for i,k in enumerate(isolated):pos[k]=(100+(i%15)*48,1380+(i//15)*35)
 assert len(pos)==len(N)
 return pos

POS=global_positions()
(TMP/'global_positions.json').write_text(json.dumps(POS),encoding='utf-8')

def draw_global(p,box):
 x,y,w,h=box
 xmin=min(a[0] for a in POS.values())-12;xmax=max(a[0] for a in POS.values())+12
 ymin=min(a[1] for a in POS.values())-12;ymax=max(a[1] for a in POS.values())+12
 z=min(w/(xmax-xmin),h/(ymax-ymin));ox=x+(w-(xmax-xmin)*z)/2;oy=y+(h-(ymax-ymin)*z)/2
 def tr(k):a,b=POS[k];return (ox+(a-xmin)*z,oy+(b-ymin)*z)
 for e in E:
  a,b=tr(e['source']),tr(e['target'])
  if e['source']==e['target']:
   p.circle(a[0]+3,a[1]-3,3,'#FFFFFF','#D5DEE3',0.5)
  else:p.line([a,b], '#DCE4E9' if e['type']=='HAS_FACE' else '#BFCFD8',0.5 if e['type']=='HAS_FACE' else 0.8)
 for k,n in N.items():
  c=category(n);r=1.65 if c=='face' else (2.0 if c=='ontology' else 4.1)
  p.circle(*tr(k),r,PAL[c][1])
 # The two dense fans are the true 737-face jaw plates.
 for k,dx in [('193',-30),('993',20)]:
  a,b=tr(k);p.text(a+dx,b-103,'737 Face',22,GREY,'middle')
 return tr

p=Drawing('虎钳_原始案例与知识图谱')
p.text(50,65,'机用虎钳：原始案例与可追溯知识图谱',47,INK,bold=True)
p.text(50,114,'图纸与说明书保留来源，产品语义关联STEP实例和几何对象',30,GREY)
p.line([(50,139),(2350,139)],LIGHT,2)
p.line([(795,185),(795,1640)],LIGHT,1.4)

p.heading(50,192,'(a) 原始案例材料')
p.legacy(50,220,680,620,border=True)
# All raw-material imagery comes from the previously delivered single-page plate.
pl=680/1800
p.rect(50+760*pl,220+1050*pl,370*pl,187*pl,None,ACCENT,2.6)
p.rect(50+1180*pl,220+1367*pl,570*pl,56*pl,None,ACCENT,2.6)
p.text(50,879,'沿用前述虎钳原始材料图',29,GREY)

p.heading(50,944,'(b) huqian-kg 全貌')
p.text(50,990,'2,136个节点 / 2,249条关系',32,INK)
draw_global(p,(50,1010,680,540))
p.text(50,1598,'含1,949个Face及45个本体定义节点',27,GREY)
p.text(50,1640,'全貌显示全部节点和关系，局部显示方向与语义',25,GREY)

p.heading(850,192,'(c) 螺杆：图纸、实例与几何')
# All links are looked up and validated against the live read-only snapshot.
p.edge('1949','HAS_COMPONENT','2313',[(1090,327),(1374,327)],(1232,294))
p.edge('2313','FROM_SOURCE','2315',[(1626,327),(1966,327)],(1796,294))
p.edge('2313','JOINED_BY','1961',[(1500,383),(1500,526)],(1626,469))
p.edge('2313','MAPS_TO','2314',[(1626,371),(1840,521),(1966,582)],(1830,462))
p.edge('1826','MAPS_TO','2314',[(2090,794),(2090,638)],(2222,737))
p.edge('1826','HAS_FACE','1827',[(1966,850),(1626,850)],(1796,815))
p.node('1949',966,327,'机用虎钳')
p.node('2313',1500,327,'螺杆','Part · 语义',attrs=['quantity=1   material=45'])
p.node('2315',2090,327,'螺杆工作图','Image',w=292,h=180)
p.legacy(1980,357,220,102,(760,1050,1130,1237))
p.node('1961',1500,582,['螺纹传动副'],'JointType',attrs=['threaded_transmission_pair'])
p.node('2314',2090,582,'螺杆','StepComponent',attrs=['entry=0:1:1:1:11'])
p.node('1826',2090,850,'螺杆','Part · CAD',attrs=['topo_face_count=82'])
p.node('1827',1500,850,'圆柱面','Face',attrs=['face_index=0   radius=2 mm'])
p.text(850,940,'语义零件与CAD零件分别通过MAPS_TO指向同一STEP组件',29,GREY)

p.heading(850,1005,'(d) 说明书条款及来源追溯')
p.rect(850,1035,1500,73,'#FBF6F1',None)
p.legacy(870,1045,1460,52,(1190,1374,1740,1416))
p.text(850,1140,'条款1.7（前述原始材料图局部放大）',27,GREY)

p.edge('2013','RELATED_TO','2014',[(966,1224),(966,1185),(2090,1185),(2090,1224)],(1528,1172),desc='predicate_text：装配时接触面间应加')
p.edge('2013','HAS_OPEN_CLAIM','2015',[(1090,1280),(1376,1280)],(1233,1248))
p.edge('2015','CLAIM_TARGET','2014',[(1624,1280),(1966,1280)],(1795,1248))
p.edge('2015','FROM_SOURCE','1966',[(1500,1336),(1500,1464)],(1636,1413))
p.edge('1964','CONTAINS','1966',[(1110,1520),(1355,1520)],(1232,1487))
p.node('2013',966,1280,['相对运动的','零件'],'OpenEntity',w=250,h=112)
p.node('2015',1500,1280,'装配润滑要求','OpenClaim',attrs=['confidence=0.95'])
p.node('2014',2090,1280,'润滑油（脂）','OpenEntity',w=270)
p.node('1964',966,1520,'设计说明书节选','Doc',w=288,attrs=['原说明书第27–29页'])
p.node('1966',1500,1520,'装配要求文本','Chunk',w=290,attrs=['page=1（对应原说明书p.27）'])
p.text(1850,1499,'OpenClaim保留原文证据',28,GREY)
p.text(1850,1542,'source_id及字符定位243–266',27,GREY)

p.line([(50,1670),(2350,1670)],LIGHT,2)
legend=[('product','产品 / 零件'),('face','几何面'),('source','来源 / 组件'),('parameter','连接 / 参数'),('process','工序 / 动作 / 工具'),('open','开放实体 / 规则')]
xx=50
for cat,title in legend:
 p.circle(xx+12,1719,10,PAL[cat][0],PAL[cat][1],2)
 p.text(xx+36,1730,title,28,GREY)
 xx+=380
p.text(50,1780,'子图节点与边均来自当前Neo4j；为便于阅读，长名称采用简称，Part的语义/CAD说明为显示标注。',24,GREY)
p.save()

# Reproducible native overview companion, without screenshot rasterization of the graph.
W,H=1800,1800;S=180/W*72/25.4
g=Drawing('虎钳_知识图谱全貌_独立版')
g.svg[0]=f'<svg xmlns="http://www.w3.org/2000/svg" width="180mm" height="180mm" viewBox="0 0 {W} {H}"><rect width="1800" height="1800" fill="white"/>'
g.text(50,70,'机用虎钳知识图谱全貌',44,INK,bold=True)
g.text(50,119,'2,136个节点，2,249条关系；节点和连接均来自当前数据库',28,GREY)
draw_global(g,(80,170,1640,1460))
g.line([(50,1680),(1750,1680)],LIGHT,2)
xx=50
for cat,title in legend:
 g.circle(xx+9,1720,8,PAL[cat][0],PAL[cat][1],2)
 g.text(xx+27,1729,title,22,GREY)
 xx+=290
g.text(50,1780,'底部灰色点为45个无连接的本体定义节点；全图未抽样，局部缩放不改变拓扑。',24,GREY)
g.save()

audit={
 'database':DATA['database'],'exported_at_utc':DATA['exported_at_utc'],
 'nodes':len(N),'relationships':len(E),'labels':dict(Counter(l for n in N.values() for l in n['labels'])),
 'node_and_edge_sampling':False,'source_plate':str(SOURCE),
 'source_plate_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
 'figure_local_nodes':[n['id'] for n in p.spec['nodes']],
 'figure_local_relationships':p.spec['edges'],
 'display_alias_notes':{'Part · 语义':'Actual label: Part; source semantic part node','Part · CAD':'Actual label: Part; source CAD part node','装配润滑要求':'OpenClaim display alias for evidence_text','设计说明书节选':'Doc display alias for source file'},
 'scope':'Vise only; existing database read without mutation.',
}
(OUT/'图谱数据与图形核对.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'图注与使用说明.txt').write_text('建议图注：机用虎钳原始案例与可追溯知识图谱。(a) 前述整理后的原始案例材料；(b) 当前Neo4j中的完整图谱；(c) 螺杆语义零件、图纸、STEP组件与CAD几何面的关联；(d) 说明书润滑条款的开放实体、规则声明及文本来源。图谱全貌显示2136个节点和2249条关系，其中1949个Face节点，另含45个无连接的本体定义节点。放大子图保留实际边类型及方向。\n\n原始数据图片直接使用此前交付的虎钳原始材料图，所有局部截图均从该图裁切。未使用新绘制文档或生成式图像替代原始证据。\n语义Part和CAD Part在数据库中都是Part标签，图中的角色说明用于区分两个实际节点，并非新增标签。显示简称不修改数据库名称。Chunk.page=1指节选文件的第一页，对应原说明书第27页。\nHAS_MATING在全局图中保留数据库原有连接，未将其中的几何候选提升为真实装配接触。局部展示的边全部在当前数据库快照中逐条校验。\n\n主图：180×135 mm；矢量PDF与SVG保留文字、节点和关系的独立对象。独立全貌图：180×180 mm。PNG以600 dpi导出。\n',encoding='utf-8')
print('Validated',len(p.spec['nodes']),'local node displays and',len(p.spec['edges']),'actual relationship displays.')
print('Overview includes',len(N),'nodes and',len(E),'relationships.')
