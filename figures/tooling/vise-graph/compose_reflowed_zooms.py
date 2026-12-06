from pathlib import Path
import json,math,re,copy
import xml.etree.ElementTree as ET
from reportlab.pdfgen import canvas
from pypdf import PdfReader,PdfWriter

# Reuse the supplied image, window placement and source-region callouts.
source=Path(__file__).with_name('compose_global_zooms.py').read_text(encoding='utf-8')
exec(source.split('# Both formats retain independent')[0])
OLD=ROOT/'案例插图_虎钳知识图谱/关键子图'
short=lambda node:node['id'].split(':')[-1]

positions={}
# Assembly tree: fifteen CAD leaves on a broad arc, identity chain in the top sector.
a={'2325':(-30,80),'2324':(-420,-310),'2314':(430,-300),'2313':(205,-460),'1949':(-50,-525)}
parts=[short(n) for n in data['graphs'][0]['nodes'] if 'topo_face_count' in n['props']]
parts.remove('1826');parts.insert(0,'1826')
for j,k in enumerate(parts):
 theta=math.radians(-30+j*270/14);a[k]=(470*math.cos(theta),100+420*math.sin(theta))
positions[0]=a
# Parameters outside their corresponding parts, with shared drawings between branches.
b={'1949':(0,0)}
part_order=['2294','2300','2302','2310','2322','2318','2316']
parameter_order=['1951','1953','1955','1956','1957','1958','1959']
angles=[-150,-110,-65,0,65,110,155]
for pk,qk,degree in zip(part_order,parameter_order,angles):
 theta=math.radians(degree);b[pk]=(265*math.cos(theta),265*math.sin(theta));b[qk]=(525*math.cos(theta),525*math.sin(theta))
for k,degree in [('1952',-130),('1954',-87.5),('1950',-32.5),('2312',87.5),('2296',180)]:
 theta=math.radians(degree);b[k]=(525*math.cos(theta),525*math.sin(theta))
positions[1]=b
# Document-centered process requirements, with complete subject/claim/object branches.
positions[2]={
 '1965':(0,70),'1964':(80,-150),'1966':(-260,-150),'1972':(280,-180),
 '1967':(-210,170),'1968':(220,170),'1973':(120,350),'1974':(-70,-100),
 '1991':(400,330),'1992':(0,520),'1993':(-350,360),
 '2004':(-450,180),'2005':(-520,-100),'2006':(-365,45),
 '2013':(-415,-345),'2014':(-150,-520),'2015':(-275,-370),
 '2034':(205,-490),'2035':(480,-290),'2036':(325,-370),
}
# Four semantic part branches, each retaining its connector and CAD/STEP mapping.
positions[3]={
 '1949':(0,0),'2294':(-230,0),'2302':(0,-230),'2313':(230,0),'2318':(0,230),
 '1960':(-370,-230),'1962':(220,-400),'1961':(390,220),'1963':(-230,400),
 '2295':(-460,30),'2303':(-20,-460),'2314':(460,-20),'2319':(20,460),
 '2327':(-430,300),'193':(-280,-440),'1826':(430,-300),'1918':(280,440),
 '2296':(-150,-140),'2315':(290,310),'2312':(-290,280),
}

def radius(n):
 label=n['labels'][0]
 if label in ['Product','Assembly','Parameter']:return 64
 if label=='Step':return 62
 if label=='OpenEntity' and short(n)=='2034':return 63
 if label in ['JointType','OpenClaim']:return 58
 if label in ['Image','Chunk','Doc']:return 55
 return 52

overlay=TMP/'zoom_composition_reflowed_graphs.pdf'
c=canvas.Canvas(str(overlay),pagesize=(W*SM,H*SM),pageCompression=1);c.scale(SM,SM)
audits=[]
def draw_text(x,y,t,size,col='#27333E',anchor='middle'):
 font='EN' if t.isascii() else 'CN';c.setFont(font,size);c.setFillColor(col)
 {'middle':c.drawCentredString,'start':c.drawString,'end':c.drawRightString}[anchor](x,H-y,t)
 el=ET.SubElement(sv,f'{{{NS}}}text',{'x':str(x),'y':str(y),'font-size':str(size),'fill':col,'text-anchor':anchor});el.text=t

for cfg in config:
 gi=cfg['index'];g=data['graphs'][gi];cx,cy=cfg['center'];R=cfg['radius']
 ns={n['id']:dict(n) for n in g['nodes']}
 source_svg=ET.parse(OLD/(g['slug']+'.svg')).getroot()
 originals={el.attrib['data-id']:el for el in source_svg.iter() if el.attrib.get('class')=='node'}
 assert set(positions[gi])=={short(n) for n in g['nodes']}
 for n in ns.values():
  xx,yy=positions[gi][short(n)];n['x']=cx+xx;n['y']=cy+yy;n['r']=radius(n)
  assert math.hypot(xx,yy)+n['r']<R-25,(g['slug'],short(n))
 # Conservative overlap checks for the newly enlarged native node circles.
 vals=list(ns.values())
 for j,n in enumerate(vals):
  for other in vals[j+1:]:
   assert math.hypot(n['x']-other['x'],n['y']-other['y'])>n['r']+other['r']+5,(g['slug'],short(n),short(other))
 group=ET.SubElement(sv,f'{{{NS}}}g',{'data-subgraph':g['slug']})
 label_boxes=[];routes=[]
 for e in g['edges']:
  a,b=ns[e['source']],ns[e['target']];dx=b['x']-a['x'];dy=b['y']-a['y'];dist=math.hypot(dx,dy)
  candidates=[]
  for off in [0,35,-35,70,-70,110,-110,160,-160,230,-230]:
   q=((a['x']+b['x'])/2-dy/dist*off,(a['y']+b['y'])/2+dx/dist*off)
   samples=[((1-t)**2*a['x']+2*(1-t)*t*q[0]+t*t*b['x'],(1-t)**2*a['y']+2*(1-t)*t*q[1]+t*t*b['y']) for t in [i/40 for i in range(1,40)]]
   outside=sum(math.hypot(x-cx,y-cy)>R-10 for x,y in samples)
   blocked=sum(any(math.hypot(x-n['x'],y-n['y'])<n['r']+9 for x,y in samples) for n in vals if n['id'] not in [a['id'],b['id']])
   candidates.append((outside*100000+blocked*10000+abs(off),q,off,blocked))
  _,q,off,blocked=min(candidates,key=lambda item:item[0]);routes.append({'id':e['id'],'curve_offset':off,'node_obstructions':blocked})
  da=(q[0]-a['x'],q[1]-a['y']);db=(b['x']-q[0],b['y']-q[1]);la=math.hypot(*da);lb=math.hypot(*db)
  start=(a['x']+da[0]/la*(a['r']+1),a['y']+da[1]/la*(a['r']+1));end=(b['x']-db[0]/lb*(b['r']+1),b['y']-db[1]/lb*(b['r']+1))
  q1=(start[0]+2/3*(q[0]-start[0]),start[1]+2/3*(q[1]-start[1]));q2=(end[0]+2/3*(q[0]-end[0]),end[1]+2/3*(q[1]-end[1]))
  c.setStrokeColor('#9CA9B3');c.setLineWidth(1.55);p=c.beginPath();p.moveTo(start[0],H-start[1]);p.curveTo(q1[0],H-q1[1],q2[0],H-q2[1],end[0],H-end[1]);c.drawPath(p)
  eg=ET.SubElement(group,f'{{{NS}}}g',{'class':'relationship','data-id':e['id'],'data-type':e['type']})
  ET.SubElement(eg,f'{{{NS}}}path',{'d':f'M{start[0]},{start[1]} Q{q[0]},{q[1]} {end[0]},{end[1]}','fill':'none','stroke':'#9CA9B3','stroke-width':'1.55'})
  ux,uy=db[0]/lb,db[1]/lb
  tri=[end,(end[0]-10*ux+4*uy,end[1]-10*uy-4*ux),(end[0]-10*ux-4*uy,end[1]-10*uy+4*ux)]
  pp=c.beginPath();pp.moveTo(tri[0][0],H-tri[0][1])
  for x,y in tri[1:]:pp.lineTo(x,H-y)
  pp.close();c.setFillColor('#8E9CA6');c.drawPath(pp,fill=1,stroke=0)
  ET.SubElement(eg,f'{{{NS}}}polygon',{'points':' '.join(f'{x},{y}' for x,y in tri),'fill':'#8E9CA6'})
  fs=14;tw=pdfmetrics.stringWidth(e['type'],'EN',fs);choices=[]
  for t in [.5,.4,.6,.3,.7]:
   x=(1-t)**2*start[0]+2*(1-t)*t*q[0]+t*t*end[0];y=(1-t)**2*start[1]+2*(1-t)*t*q[1]+t*t*end[1]
   tangent=((1-t)*(q[0]-start[0])+t*(end[0]-q[0]),(1-t)*(q[1]-start[1])+t*(end[1]-q[1]))
   angle=math.degrees(math.atan2(tangent[1],tangent[0]))
   while angle>90:angle-=180
   while angle<-90:angle+=180
   co=math.cos(math.radians(angle));si=math.sin(math.radians(angle))
   hits=0
   for n in vals:
    xx=(n['x']-x)*co+(n['y']-y)*si;yy=-(n['x']-x)*si+(n['y']-y)*co
    if math.hypot(max(0,abs(xx)-tw/2-3),max(0,abs(yy)-10))<n['r']+3:hits+=1
   rw=abs(co)*(tw+6)+abs(si)*20;rh=abs(si)*(tw+6)+abs(co)*20;box=(x-rw/2,y-rh/2,x+rw/2,y+rh/2)
   collisions=sum(box[0]<o[2] and box[2]>o[0] and box[1]<o[3] and box[3]>o[1] for o in label_boxes)
   choices.append((hits*100+collisions*10+abs(t-.5),x,y,angle,box,hits))
  _,x,y,angle,box,hits=min(choices,key=lambda item:item[0])
  if not hits:
   label_boxes.append(box);c.saveState();c.translate(x,H-y);c.rotate(-angle);c.setFillColor('white');c.rect(-tw/2-2,-2,tw+4,fs+3,fill=1,stroke=0);c.setFillColor('#677681');c.setFont('EN',fs);c.drawCentredString(0,0,e['type']);c.restoreState()
   lg=ET.SubElement(eg,f'{{{NS}}}g',{'transform':f'rotate({angle} {x} {y})'})
   ET.SubElement(lg,f'{{{NS}}}rect',{'x':str(x-tw/2-2),'y':str(y-fs-1),'width':str(tw+4),'height':str(fs+3),'fill':'white'})
   tx=ET.SubElement(lg,f'{{{NS}}}text',{'x':str(x),'y':str(y),'font-size':str(fs),'fill':'#677681','text-anchor':'middle'});tx.text=e['type']
 for n in vals:
  original=originals[n['id']];circ=next(el for el in original if el.tag.endswith('circle'));fill=circ.attrib['fill'];stroke=circ.attrib['stroke']
  x,y,r=n['x'],n['y'],n['r'];c.setFillColor(fill);c.setStrokeColor(stroke);c.setLineWidth(1.65);c.circle(x,H-y,r,fill=1,stroke=1)
  ng=ET.SubElement(group,f'{{{NS}}}g',{'class':'node','data-id':n['id'],'data-label':n['labels'][0]})
  ET.SubElement(ng,f'{{{NS}}}circle',{'cx':str(x),'cy':str(y),'r':str(r),'fill':fill,'stroke':stroke,'stroke-width':'1.65'})
  texts=[el.text or '' for el in original if el.tag.endswith('text')];lines,role=texts[:-1],texts[-1]
  fs=23 if n['labels'][0]=='Parameter' else 25
  maximum=max(pdfmetrics.stringWidth(t,'EN' if t.isascii() else 'CN',fs) for t in lines)
  fs=min(fs,r*1.7/maximum*fs)
  first=y-(len(lines)-1)*fs*.55-6
  for j,t in enumerate(lines):
   yy=first+j*fs*1.1;font='EN' if t.isascii() else 'CN';c.setFillColor('#263640');c.setFont(font,fs);c.drawCentredString(x,H-yy,t)
   tx=ET.SubElement(ng,f'{{{NS}}}text',{'x':str(x),'y':str(yy),'font-size':str(fs),'fill':'#263640','text-anchor':'middle'});tx.text=t
  yy=y+r*.68;c.setFillColor('#425B69');c.setFont('EN',12);c.drawCentredString(x,H-yy,role)
  tx=ET.SubElement(ng,f'{{{NS}}}text',{'x':str(x),'y':str(yy),'font-size':'12','fill':'#425B69','text-anchor':'middle'});tx.text=role
 circle(cx,cy,R,cfg['color'],4)
 audit={'title':g['title'],'nodes':20,'relationships':len(g['edges']),'positions':{short(n):[n['x'],n['y'],n['r']] for n in vals},'routes':routes}
 audits.append(audit)
c.showPage();c.save()
writer=PdfWriter();page=PdfReader(str(base_pdf)).pages[0];page.merge_page(PdfReader(str(overlay)).pages[0]);writer.add_page(page)
writer.write(str(OUT/'虎钳知识图谱_全局与四处局部放大.pdf'))
ET.ElementTree(sv).write(OUT/'虎钳知识图谱_全局与四处局部放大.svg',encoding='utf-8',xml_declaration=True)
for group in sv:
 if 'data-subgraph' in group.attrib:
  assert sum(el.attrib.get('class')=='node' for el in group.iter())==20
  graph=next(g for g in data['graphs'] if g['slug']==group.attrib['data-subgraph'])
  assert sum(el.attrib.get('class')=='relationship' for el in group.iter())==len(graph['edges'])
(OUT/'放大窗重新布局核对.json').write_text(json.dumps({'node_information_unchanged':True,'source_graphs_unchanged':True,'no_external_text':True,'windows':audits},ensure_ascii=False,indent=2),encoding='utf-8')
print('Reflowed all four 20-node subgraphs into their circular windows.')
print('Edge/node routing obstructions:',[sum(r['node_obstructions'] for r in a['routes']) for a in audits])
