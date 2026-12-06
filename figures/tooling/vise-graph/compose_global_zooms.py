from pathlib import Path
import json,math,re,base64,copy,html,hashlib
import xml.etree.ElementTree as ET
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader,PdfWriter,Transformation
from pypdf.generic import DecodedStreamObject,RectangleObject,NameObject

ROOT=Path(__file__).resolve().parent.parent
TMP=ROOT/'.codex-kg-layout'
SRC=ROOT/'案例插图_虎钳知识图谱/关键子图'
OUT=ROOT/'案例插图_虎钳知识图谱/全局与局部放大'
OUT.mkdir(exist_ok=True)
BASE=Path('C:/Users/vv339/AppData/Local/Temp/codex-clipboard-cdc0388e-5c08-4308-badc-51dc1b7c4c02.png')
data=json.loads((TMP/'subgraphs_layout.json').read_text(encoding='utf-8'))
W,H=4200,2800;SM=420/W*72/25.4
BX,BY,BW=850,230,2500;BH=BW*966/1058;BS=BW/1058
NS='http://www.w3.org/2000/svg';ET.register_namespace('',NS)
pdfmetrics.registerFont(TTFont('CN','C:/Windows/Fonts/simhei.ttf'))
pdfmetrics.registerFont(TTFont('EN','C:/Windows/Fonts/arial.ttf'))

# Nearby windows follow the geographic location of the corresponding source region.
config=[
 {'index':0,'center':(3540,2130),'radius':650,'focus':(601,584,74),'color':'#427C9D'},
 {'index':1,'center':(660,670),'radius':650,'focus':(267,251,73),'color':'#B38648'},
 {'index':2,'center':(3540,670),'radius':650,'focus':(711,235,110),'color':'#916FB0'},
 {'index':3,'center':(660,2130),'radius':650,'focus':(521,420,58),'color':'#438E86'},
]
sv=ET.Element(f'{{{NS}}}svg',{'width':'420mm','height':'280mm','viewBox':f'0 0 {W} {H}'})
ET.SubElement(sv,f'{{{NS}}}rect',{'width':str(W),'height':str(H),'fill':'white'})
style=ET.SubElement(sv,f'{{{NS}}}style');style.text='text{font-family:Arial,"Microsoft YaHei",SimHei,sans-serif}'
ET.SubElement(sv,f'{{{NS}}}image',{'x':str(BX),'y':str(BY),'width':str(BW),'height':str(BH),'href':'data:image/png;base64,'+base64.b64encode(BASE.read_bytes()).decode()})

base_pdf=TMP/'zoom_composition_base.pdf'
c=canvas.Canvas(str(base_pdf),pagesize=(W*SM,H*SM),pageCompression=1);c.scale(SM,SM)
c.setFillColor('white');c.rect(0,0,W,H,fill=1,stroke=0)
c.drawImage(ImageReader(str(BASE)),BX,H-BY-BH,BW,BH,mask='auto')
def line(points,color,width=3):
 c.setStrokeColor(color);c.setLineWidth(width)
 p=c.beginPath();p.moveTo(points[0][0],H-points[0][1])
 for x,y in points[1:]:p.lineTo(x,H-y)
 c.drawPath(p)
 ET.SubElement(sv,f'{{{NS}}}polyline',{'points':' '.join(f'{x:.3f},{y:.3f}' for x,y in points),'fill':'none','stroke':color,'stroke-width':str(width)})
def circle(x,y,r,col,width=3.5,fill=None):
 c.setStrokeColor(col);c.setLineWidth(width)
 if fill:c.setFillColor(fill)
 c.circle(x,H-y,r,fill=bool(fill),stroke=1)
 ET.SubElement(sv,f'{{{NS}}}circle',{'cx':str(x),'cy':str(y),'r':str(r),'fill':fill or 'none','stroke':col,'stroke-width':str(width)})
def plain_text(x,y,t,size=40,col='#293B47',anchor='middle',target=sv,canv=None):
 canv=canv or c
 font='EN' if t.isascii() else 'CN';canv.setFont(font,size);canv.setFillColor(col)
 {'middle':canv.drawCentredString,'start':canv.drawString,'end':canv.drawRightString}[anchor](x,H-y,t)
 el=ET.SubElement(target,f'{{{NS}}}text',{'x':str(x),'y':str(y),'font-size':str(size),'fill':col,'text-anchor':anchor});el.text=t

for cfg in config:
 lx,ly=cfg['center'];lr=cfg['radius'];fx0,fy0,fr0=cfg['focus']
 fx,fy,fr=BX+fx0*BS,BY+fy0*BS,fr0*BS
 cfg['global_focus']=(fx,fy,fr)
 theta=math.atan2(ly-fy,lx-fx)
 ends=[]
 for off in [-.47,.47]:
  start=(fx+fr*math.cos(theta+off),fy+fr*math.sin(theta+off))
  end=(lx-lr*math.cos(theta-off),ly-lr*math.sin(theta-off))
  ends.append((start,end))
 pts=[ends[0][0],ends[0][1],ends[1][1],ends[1][0]]
 c.saveState();c.setFillColor(cfg['color']);c.setFillAlpha(.045)
 p=c.beginPath();p.moveTo(pts[0][0],H-pts[0][1])
 for x,y in pts[1:]:p.lineTo(x,H-y)
 p.close();c.drawPath(p,fill=1,stroke=0);c.restoreState()
 ET.SubElement(sv,f'{{{NS}}}polygon',{'points':' '.join(f'{x:.3f},{y:.3f}' for x,y in pts),'fill':cfg['color'],'fill-opacity':'.045'})
 for start,end in ends:line([start,end],cfg['color'],2.7)
 circle(fx,fy,fr,cfg['color'],4.3)
 circle(lx,ly,lr,cfg['color'],4,'white')
c.showPage();c.save()

# Both formats retain independent native SVG/PDF graph objects within the windows.
writer=PdfWriter();main=PdfReader(str(base_pdf)).pages[0]
audit=[]
defs=ET.SubElement(sv,f'{{{NS}}}defs')
for cfg in config:
 i=cfg['index'];g=data['graphs'][i];cx,cy=cfg['center'];R=cfg['radius']
 source_svg=ET.fromstring((SRC/(g['slug']+'.svg')).read_text(encoding='utf-8'))
 graph_groups=[child for child in source_svg if child.attrib.get('id') in ['relationships','nodes']]
 assert len(graph_groups)==2
 x0,y0,x1,y1=65,145,g['width']-65,g['height']-95
 mx,my=(x0+x1)/2,(y0+y1)/2
 envelope=max(math.hypot(n['x']-mx,n['y']-my)+n['radius']+4 for n in g['nodes'])
 # Include the actual curved edges and relation-caption backgrounds in the fit.
 for group in graph_groups:
  for el in group.iter():
   local=el.tag.split('}')[-1]
   if local=='path':
    vals=list(map(float,re.findall(r'-?\d+(?:\.\d+)?',el.attrib.get('d',''))))
    if len(vals)==6:
     ax,ay,qx,qy,bx,by=vals
     for j in range(21):
      t=j/20;x=(1-t)**2*ax+2*(1-t)*t*qx+t*t*bx;y=(1-t)**2*ay+2*(1-t)*t*qy+t*t*by
      envelope=max(envelope,math.hypot(x-mx,y-my)+20)
 z=610/envelope;offset=0
 cfg['scale']=z
 clipid=f'window_clip_{i}'
 clip=ET.SubElement(defs,f'{{{NS}}}clipPath',{'id':clipid})
 ET.SubElement(clip,f'{{{NS}}}circle',{'cx':str(cx),'cy':str(cy),'r':str(R-4)})
 holder=ET.SubElement(sv,f'{{{NS}}}g',{'clip-path':f'url(#{clipid})','data-subgraph':g['slug']})
 nested=ET.SubElement(holder,f'{{{NS}}}g',{'transform':f'translate({cx-mx*z:.6f} {cy+offset-my*z:.6f}) scale({z:.9f})'})
 for group in graph_groups:
  cp=copy.deepcopy(group)
  for el in cp.iter():
   if 'id' in el.attrib:el.attrib['id']=f'subgraph_{i}_'+el.attrib['id']
  nested.append(cp)
 # Verify that all twenty node circles fit completely inside the zoom window.
 clearance=min(R-(math.hypot((n['x']-mx)*z,(n['y']-my)*z+offset)+n['radius']*z) for n in g['nodes'])
 assert clearance>20,(g['slug'],clearance)

 page=PdfReader(str(SRC/(g['slug']+'.pdf'))).pages[0]
 SO=210/g['width']*72/25.4
 page.cropbox=RectangleObject([x0*SO,(g['height']-y1)*SO,x1*SO,(g['height']-y0)*SO])
 scx=mx*SO;scy=(g['height']-my+offset/z)*SO;sr=R*SO/z
 k=.5522847498307936
 clip_command=(f'q\n{scx+sr:.8f} {scy:.8f} m\n'
  f'{scx+sr:.8f} {scy+k*sr:.8f} {scx+k*sr:.8f} {scy+sr:.8f} {scx:.8f} {scy+sr:.8f} c\n'
  f'{scx-k*sr:.8f} {scy+sr:.8f} {scx-sr:.8f} {scy+k*sr:.8f} {scx-sr:.8f} {scy:.8f} c\n'
  f'{scx-sr:.8f} {scy-k*sr:.8f} {scx-k*sr:.8f} {scy-sr:.8f} {scx:.8f} {scy-sr:.8f} c\n'
  f'{scx+k*sr:.8f} {scy-sr:.8f} {scx+sr:.8f} {scy-k*sr:.8f} {scx+sr:.8f} {scy:.8f} c\nh W n\n').encode('ascii')
 stream=DecodedStreamObject();stream.set_data(clip_command+page.get_contents().get_data()+b'\nQ\n');page[NameObject('/Contents')]=stream
 a=SM*z/SO;tx=SM*(cx-mx*z);ty=SM*(H-cy-offset-(g['height']-my)*z)
 main.merge_transformed_page(page,Transformation().scale(a).translate(tx,ty),over=True,expand=False)
 audit.append({'title':g['title'],'nodes':len(g['nodes']),'relationships':len(g['edges']),
  'source_svg':str(SRC/(g['slug']+'.svg')),'source_pdf':str(SRC/(g['slug']+'.pdf')),
  'window_center':(cx,cy),'window_radius':R,'base_focus_px':cfg['focus'],'base_focus_display':cfg['global_focus'],
  'minimum_node_clip_clearance':clearance,'node_ids':[n['id'] for n in g['nodes']],
  'relationship_ids':[e['id'] for e in g['edges']]})

# Topmost labels and borders stay separate from source graph content.
overlay_pdf=TMP/'zoom_composition_labels.pdf'
c=canvas.Canvas(str(overlay_pdf),pagesize=(W*SM,H*SM),pageCompression=1);c.scale(SM,SM)
for cfg in config:
 i=cfg['index'];g=data['graphs'][i];cx,cy=cfg['center'];r=cfg['radius']
 circle(cx,cy,r,cfg['color'],4)
c.showPage();c.save()
main.merge_page(PdfReader(str(overlay_pdf)).pages[0]);writer.add_page(main)
writer.write(str(OUT/'虎钳知识图谱_全局与四处局部放大.pdf'))
ET.ElementTree(sv).write(OUT/'虎钳知识图谱_全局与四处局部放大.svg',encoding='utf-8',xml_declaration=True)

tree=ET.parse(OUT/'虎钳知识图谱_全局与四处局部放大.svg')
for cfg in config:
 group=next(el for el in tree.getroot().iter() if el.attrib.get('data-subgraph')==data['graphs'][cfg['index']]['slug'])
 assert sum(el.attrib.get('class')=='node' for el in group.iter())==20
 assert sum(el.attrib.get('class')=='relationship' for el in group.iter())==len(data['graphs'][cfg['index']]['edges'])
(OUT/'素材与放大区核对.json').write_text(json.dumps({'base_image':str(BASE),'base_image_sha256':hashlib.sha256(BASE.read_bytes()).hexdigest(),
 'base_image_original_preserved':True,'windows':audit,'region_selection':'Representative visual locations; inset layouts reuse the four verified source subgraphs.'},ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'说明.txt').write_text('底图为用户本轮提供的完整知识图谱图片，原图透明背景保留，置于白色画布上。\n四处放大窗直接复用此前已核对的四张20节点子图，不重新生成知识内容。放大窗均保留节点、关系线及文字的原生矢量对象。\n底图上的圆形框选用于标示代表区域；对应的20节点子图经过重新排布，不是底图像素的机械放大。\n1装配层次与实例映射：右下；2关键参数与图纸来源：左上；3装配要求、动作与工具：右上；4连接类型与跨模态追溯：左下。\n同色框线及两条引线连接各放大窗与底图代表区域。\n',encoding='utf-8')
print('Composed all four subgraphs; node counts:',[a['nodes'] for a in audit])
