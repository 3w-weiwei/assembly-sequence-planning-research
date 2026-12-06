from pathlib import Path
from collections import defaultdict,Counter
import json,math,html,re,unicodedata
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'案例插图_虎钳知识图谱/关键子图'
OUT.mkdir(exist_ok=True)
data=json.loads((ROOT/'.codex-kg-layout/subgraphs_layout.json').read_text(encoding='utf-8'))
source=json.loads((ROOT/'.codex-kg-layout/neo4j_readonly_snapshot.json').read_text(encoding='utf-8'))
allns={n['id']:n for n in source['nodes']}
source_edges={e['id']:e for e in source['edges']}
short=lambda n:n['id'].split(':')[-1]
palette={
 'Part':('#54CEBE','#34A99C'),'Assembly':('#FDA76D','#D58346'),'Product':('#FDA76D','#D58346'),
 'Image':('#CDAEF1','#A78ACB'),'Parameter':('#FFD575','#D4AC4D'),'JointType':('#F7D9A0','#C7AC78'),
 'Doc':('#F99595','#CF7272'),'Chunk':('#B8A5E1','#9281B8'),'Step':('#F2D15C','#C4A943'),
 'Action':('#E5A1C8','#BE7BA4'),'Equipment':('#9AC8E8','#74A1C1'),
 'OpenEntity':('#68BDF6','#4C96C5'),'OpenClaim':('#FB95AF','#D0728C'),
 'StepComponent':('#A8DFD9','#7EB9B2'),'StepFile':('#B8CEEA','#90A9C7'),
}
pdfmetrics.registerFont(TTFont('CN','C:/Windows/Fonts/simhei.ttf'))
pdfmetrics.registerFont(TTFont('EN','C:/Windows/Fonts/arial.ttf'))

param_captions={
 '1951':['螺纹孔','2×M8-6H','深14 mm'],'1953':['螺纹孔','2×M8-6H','深14 mm'],
 '1955':['沉孔组 ×2','φ9/φ17, 90°','孔距40 mm'],
 '1956':['外螺纹','M10×1-5g6g'],
 '1957':['小垫圈尺寸','φ24/φ13×4 mm'],
 '1958':['配作销孔','φ4 mm'],
 '1959':['大垫圈尺寸','φ30/φ19×4 mm'],
}
aliases={
 '1949':['机用虎钳'],'2324':['机用虎钳','产品模型'],'2325':['虎钳装配体'],
 '1950':['钳口板工作图'],'1952':['固定钳座','工作图'],'1954':['活动钳身','零件图'],
 '2296':['虎钳装配图'],'2312':['小零件图'],'2315':['螺杆工作图'],
 '1960':['滑动导向副'],'1961':['螺纹传动副'],'1962':['螺钉紧固','连接'],'1963':['横销连接'],
 '1964':['设计说明书'],'1965':['装配技术','要求'],
 '1966':['基本要求','原文p.27'],'1972':['螺纹连接要求','原文p.28'],
 '2006':['装配前','清理清洗'],'2015':['接触面','加润滑油'],
 '2036':['按规定','扭矩紧固'],'2034':['有扭矩要求','的紧固件'],
 '2013':['相对运动','的零件'],'2014':['润滑油','（脂）'],
 '2326':['虎钳模型','STEP文件'],
}
def normalized_cad(n):
 comps=[e['target'] for e in source['edges'] if e['source']==n['id'] and e['type']=='MAPS_TO']
 sem=[allns[e['source']] for e in source['edges'] if e['target'] in comps and e['type']=='MAPS_TO' and 'bom_item' in allns[e['source']]['props']]
 if not sem:return n['props'].get('name','Part').split('/')[-1]
 p=sem[0]['props'];name=p['name'];original=unicodedata.normalize('NFKC',n['props'].get('name','').split('/')[-1])
 if int(p.get('quantity','1'))>1:
  match=re.search(r'(\d+)$',original)
  if match:name+=match.group(1)
 return name
def captions(n):
 k=short(n);label=n['labels'][0]
 if label=='Parameter':return param_captions[k],label
 role=label
 if k in aliases:lines=aliases[k]
 else:
  p=n['props']
  if 'topo_face_count' in p:value=normalized_cad(n);role='CAD Part'
  else:value=p.get('name') or p.get('component_name') or label
  value=str(value).replace('\\','/').split('/')[-1]
  if label=='StepComponent':
   semantic=[allns[e['source']]['props']['name'] for e in source['edges'] if e['target']==n['id'] and e['type']=='MAPS_TO' and 'bom_item' in allns[e['source']]['props']]
   if semantic:value=semantic[0]
  if value.startswith('内六角螺钉'):lines=['内六角','螺钉'+value.removeprefix('内六角螺钉')]
  elif value.isascii():lines=re.findall('.{1,10}',value)
  else:lines=re.findall('.{1,5}',value)
 if label=='Assembly' and 'path' in n['props']:role='CAD Assembly'
 if label=='Part' and 'bom_item' in n['props']:role='Semantic Part'
 return lines,role

audits=[]
for gi,g in enumerate(data['graphs']):
 W,H=g['width'],g['height'];S=210/W*72/25.4
 p=canvas.Canvas(str(OUT/(g['slug']+'.pdf')),pagesize=(W*S,H*S),pageCompression=1)
 p.setTitle(g['title']);p.scale(S,S)
 sv=[f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="{210*H/W:.4f}mm" viewBox="0 0 {W:.4f} {H:.4f}"><rect width="{W}" height="{H}" fill="white"/><style>text{{font-family:Arial,"Microsoft YaHei",SimHei,sans-serif}}</style>']
 def text(x,y,t,size=24,col='#27333E',anchor='start'):
  font='EN' if t.isascii() else 'CN';p.setFont(font,size);p.setFillColor(col)
  {'start':p.drawString,'middle':p.drawCentredString,'end':p.drawRightString}[anchor](x,H-y,t)
  sv.append(f'<text x="{x:.3f}" y="{y:.3f}" fill="{col}" font-size="{size:.3f}" text-anchor="{anchor}">{html.escape(t)}</text>')
 text(55,58,f'({chr(97+gi)}) '+g['title'],40)
 text(W-55,58,f'20 nodes / {len(g["edges"])} relationships',23,'#66727D','end')
 purpose={0:'CAD装配层次与螺杆语义映射',1:'节点内显示尺寸值，并保留图纸来源',2:'清洗、润滑、紧固要求及工具与来源',3:'连接类型、规范零件与CAD/STEP身份关联'}[gi]
 text(55,103,purpose,25,'#66727D')
 ns={n['id']:n for n in g['nodes']}
 paths=[];route_records=[];label_boxes=[]
 def quadratic(a,b,off):
  dx=b['x']-a['x'];dy=b['y']-a['y'];dist=math.hypot(dx,dy)
  return ((a['x']+b['x'])/2-dy/dist*off,(a['y']+b['y'])/2+dx/dist*off)
 def sampled(a,b,q):
  return [((1-t)**2*a['x']+2*(1-t)*t*q[0]+t*t*b['x'],(1-t)**2*a['y']+2*(1-t)*t*q[1]+t*t*b['y']) for t in [i/50 for i in range(1,50)]]
 def segment_intersect(a,b,c,d):
  cross=lambda x,y,z:(y[0]-x[0])*(z[1]-x[1])-(y[1]-x[1])*(z[0]-x[0])
  return cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0
 sv.append('<g id="relationships">')
 for e in sorted(g['edges'],key=lambda e:e['type']=='FROM_SOURCE'):
  a,b=ns[e['source']],ns[e['target']]
  candidates=[]
  for off in [0,45,-45,90,-90,150,-150,230,-230,320,-320]:
   q=quadratic(a,b,off);samples=sampled(a,b,q)
   violations=sum(1 for n in g['nodes'] if n['id'] not in [a['id'],b['id']] and any(math.hypot(x-n['x'],y-n['y'])<n['radius']+16 for x,y in samples))
   candidates.append((violations*100000+abs(off),q,samples,off,violations))
  _,q,samples,offset,violations=min(candidates,key=lambda t:t[0])
  route_records.append({'edge_id':e['id'],'offset':offset,'node_obstructions':violations})
  ad=(q[0]-a['x'],q[1]-a['y']);bd=(b['x']-q[0],b['y']-q[1]);al=math.hypot(*ad);bl=math.hypot(*bd)
  start=(a['x']+ad[0]/al*(a['radius']+1),a['y']+ad[1]/al*(a['radius']+1))
  end=(b['x']-bd[0]/bl*(b['radius']+1),b['y']-bd[1]/bl*(b['radius']+1))
  c1=(start[0]+2/3*(q[0]-start[0]),start[1]+2/3*(q[1]-start[1]));c2=(end[0]+2/3*(q[0]-end[0]),end[1]+2/3*(q[1]-end[1]))
  p.setStrokeColor('#9FAAB4');p.setLineWidth(1.8);p.setFillColor('#9FAAB4')
  pp=p.beginPath();pp.moveTo(start[0],H-start[1]);pp.curveTo(c1[0],H-c1[1],c2[0],H-c2[1],end[0],H-end[1]);p.drawPath(pp)
  dpath=f'M{start[0]:.3f},{start[1]:.3f} Q{q[0]:.3f},{q[1]:.3f} {end[0]:.3f},{end[1]:.3f}'
  sv.append(f'<g class="relationship" data-id="{e["id"]}" data-type="{e["type"]}"><path d="{dpath}" fill="none" stroke="#9FAAB4" stroke-width="1.8"/>')
  ux,uy=bd[0]/bl,bd[1]/bl
  tri=[end,(end[0]-11*ux+4.3*uy,end[1]-11*uy-4.3*ux),(end[0]-11*ux-4.3*uy,end[1]-11*uy+4.3*ux)]
  ar=p.beginPath();ar.moveTo(tri[0][0],H-tri[0][1])
  for x,y in tri[1:]:ar.lineTo(x,H-y)
  ar.close();p.drawPath(ar,fill=1,stroke=0)
  sv.append('<polygon points="'+' '.join(f'{x:.3f},{y:.3f}' for x,y in tri)+'" fill="#8E9BA7"/>')
  fontsize=18
  available=math.hypot(end[0]-start[0],end[1]-start[1])
  tw=pdfmetrics.stringWidth(e['type'],'EN',fontsize)
  fontsize=max(12,min(fontsize,fontsize*max(40,available-30)/tw));tw=pdfmetrics.stringWidth(e['type'],'EN',fontsize)
  options=[]
  for fraction in [.5,.4,.6,.3,.7]:
   t=fraction
   mid=((1-t)**2*start[0]+2*(1-t)*t*q[0]+t*t*end[0],(1-t)**2*start[1]+2*(1-t)*t*q[1]+t*t*end[1])
   tangent=((1-t)*(q[0]-start[0])+t*(end[0]-q[0]),(1-t)*(q[1]-start[1])+t*(end[1]-q[1]))
   angle=math.degrees(math.atan2(tangent[1],tangent[0]))
   while angle>90:angle-=180
   while angle<-90:angle+=180
   co=math.cos(math.radians(angle));si=math.sin(math.radians(angle))
   collisions=0
   for n in g['nodes']:
    dx=n['x']-mid[0];dy=n['y']-mid[1]
    xx=dx*co+dy*si;yy=-dx*si+dy*co
    ddx=max(0,abs(xx)-(tw/2+4));ddy=max(0,abs(yy)-(fontsize+5)/2)
    if math.hypot(ddx,ddy)<n['radius']+5:collisions+=1
   rw=abs(co)*(tw+8)+abs(si)*(fontsize+7);rh=abs(si)*(tw+8)+abs(co)*(fontsize+7)
   bb=(mid[0]-rw/2,mid[1]-rh/2,mid[0]+rw/2,mid[1]+rh/2)
   overlap=sum(1 for box in label_boxes if bb[0]<box[2] and bb[2]>box[0] and bb[1]<box[3] and bb[3]>box[1])
   options.append((collisions*100+overlap*20+abs(t-.5),mid,angle,bb))
  _,mid,angle,bb=min(options,key=lambda item:item[0]);label_boxes.append(bb)
  p.saveState();p.translate(mid[0],H-mid[1]);p.rotate(-angle)
  p.setFillColor('white');p.rect(-tw/2-3,-3,tw+6,fontsize+5,fill=1,stroke=0)
  p.setFillColor('#687580');p.setFont('EN',fontsize);p.drawCentredString(0,0,e['type']);p.restoreState()
  sv.append(f'<g transform="rotate({angle:.3f} {mid[0]:.3f} {mid[1]:.3f})"><rect x="{mid[0]-tw/2-3:.3f}" y="{mid[1]-fontsize-2:.3f}" width="{tw+6:.3f}" height="{fontsize+5:.3f}" fill="white"/><text x="{mid[0]:.3f}" y="{mid[1]:.3f}" text-anchor="middle" font-size="{fontsize:.3f}" fill="#687580">{e["type"]}</text></g></g>')
 sv.append('</g><g id="nodes">')
 display=[]
 for n in g['nodes']:
  x,y,r=n['x'],n['y'],n['radius'];label=n['labels'][0];fill,stroke=palette[label]
  p.setFillColor(fill);p.setStrokeColor(stroke);p.setLineWidth(1.8);p.circle(x,H-y,r,fill=1,stroke=1)
  sv.append(f'<g class="node" data-id="{n["id"]}" data-label="{label}"><circle cx="{x:.3f}" cy="{y:.3f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>')
  lines,role=captions(n)
  fontSize=25 if label=='Parameter' else 28
  if len(lines)==1 and len(lines[0])<=3:fontSize=32
  maxw=max(pdfmetrics.stringWidth(t,'EN' if t.isascii() else 'CN',fontSize) for t in lines)
  fontSize=min(fontSize,(r*1.68)/maxw*fontSize)
  start=y-(len(lines)-1)*fontSize*.54-7
  for j,line in enumerate(lines):text(x,start+j*fontSize*1.09,line,fontSize,'#26343D','middle')
  text(x,y+r*.67,role,14.5,'#3B5361','middle')
  sv.append('</g>')
  display.append({'node_id':n['id'],'display_lines':lines,'display_role':role,'original':allns[n['id']]})
 sv.append('</g>')
 labels=sorted(set(n['labels'][0] for n in g['nodes']))
 widths=[pdfmetrics.stringWidth(l,'EN',21)+50 for l in labels]
 xx=(W-sum(widths))/2
 for label,wid in zip(labels,widths):
  fill,stroke=palette[label];p.setFillColor(fill);p.setStrokeColor(stroke);p.circle(xx+8,H-(H-42),8,fill=1,stroke=1)
  sv.append(f'<circle cx="{xx+8:.3f}" cy="{H-42:.3f}" r="8" fill="{fill}" stroke="{stroke}"/>')
  text(xx+25,H-35,label,21,'#63717D');xx+=wid
 sv.append('</svg>');p.showPage();p.save()
 out=OUT/(g['slug']+'.svg');out.write_text('\n'.join(sv),encoding='utf-8')
 tree=ET.fromstring(out.read_text(encoding='utf-8'))
 drawn_nodes={el.attrib['data-id'] for el in tree.iter() if el.attrib.get('class')=='node'}
 drawn_edges={el.attrib['data-id'] for el in tree.iter() if el.attrib.get('class')=='relationship'}
 assert drawn_nodes==set(ns) and len(drawn_nodes)==20
 assert drawn_edges=={e['id'] for e in g['edges']}
 for e in g['edges']:assert all(e[k]==source_edges[e['id']][k] for k in ['source','target','type'])
 audit={'slug':g['slug'],'title':g['title'],'purpose':g['purpose'],'node_count':len(ns),'relationship_count':len(g['edges']),
  'node_displays':display,'relationships':g['edges'],'drawing_routes':route_records,'data_source_snapshot':data['snapshot_time']}
 (OUT/(g['slug']+'_数据核对.json')).write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
 audits.append({'title':g['title'],'nodes':len(ns),'relationships':len(g['edges']),'routed_edge_obstructions':sum(r['node_obstructions'] for r in route_records)})
 print(g['slug'],W,H,'route obstructions',audits[-1]['routed_edge_obstructions'])
(OUT/'子图索引与图注.txt').write_text('机用虎钳关键子图\n\n'+ '\n'.join(f'{i+1}. {g["title"]}：{g["nodes"]}节点，{g["relationships"]}关系。' for i,g in enumerate(audits))+ '\n\n四张图均选取实际Neo4j节点和真实关系，采用与全局图一致的节点配色。\n装配层次保留完整15个CAD零件实例。为便于阅读，CAD显示名称通过同一STEP组件的规范Part名称对齐，并显示CAD/语义角色；实例数量和身份不变。\n关键参数在节点内展示原始value字段内容与单位，图纸来源通过现有FROM_SOURCE边体现。\n装配要求图展示原文规则、动作、工具和来源，不表示工序先后。\n连接追溯图展示JOINED_BY及MAPS_TO，不将几何HAS_MATING候选当作已验证连接。\n每张图均附独立SVG、PDF、600dpi PNG及逐节点逐关系核对JSON。\n',encoding='utf-8')
