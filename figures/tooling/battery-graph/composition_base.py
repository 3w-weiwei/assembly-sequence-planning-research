from pathlib import Path
import sys,json,math,copy
import xml.etree.ElementTree as ET
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader,PdfWriter,Transformation

ROOT=Path(__file__).resolve().parent.parent
TMP=ROOT/'.codex-battery-kg-layout'
MODE='macro' if '--macro' in sys.argv else 'main'
OUT=ROOT/'案例插图_锂电池知识图谱'/('关键子图' if MODE=='macro' else '全局与局部放大')
OUT.mkdir(parents=True,exist_ok=True)
FILE_STEM='02_产线工序与设备' if MODE=='macro' else '锂电池知识图谱_全局与关键子图'
data=json.loads((TMP/'selected_subgraphs.json').read_text(encoding='utf-8'))
glob=json.loads((TMP/'global_layout.json').read_text(encoding='utf-8'))
gn={n['id'].split(':')[-1]:n for n in glob['nodes']}
W,H=(1400,1400) if MODE=='macro' else (4200,3000)
SM=(210 if MODE=='macro' else 420)/W*72/25.4
NS='http://www.w3.org/2000/svg';ET.register_namespace('',NS)
pdfmetrics.registerFont(TTFont('CN','C:/Windows/Fonts/simhei.ttf'))
pdfmetrics.registerFont(TTFont('EN','C:/Windows/Fonts/arial.ttf'))
sv=ET.Element(f'{{{NS}}}svg',{'width':('210mm' if MODE=='macro' else '420mm'),'height':('210mm' if MODE=='macro' else '300mm'),'viewBox':f'0 0 {W} {H}'})
ET.SubElement(sv,f'{{{NS}}}rect',{'width':str(W),'height':str(H),'fill':'white'})
el=ET.SubElement(sv,f'{{{NS}}}style');el.text='text{font-family:Arial,"Microsoft YaHei",SimHei,sans-serif}'
COLORS=['#427C9D','#B38648','#916FB0','#438E86']
base_pdf=TMP/f'composition_base_{MODE}.pdf'
base_overlay=TMP/f'composition_base_overlay_{MODE}.pdf'
c=canvas.Canvas(str(base_overlay),pagesize=(W*SM,H*SM),pageCompression=1);c.scale(SM,SM)
def line(points,color,width=3):
 c.setStrokeColor(color);c.setLineWidth(width);p=c.beginPath();p.moveTo(points[0][0],H-points[0][1])
 for x,y in points[1:]:p.lineTo(x,H-y)
 c.drawPath(p);ET.SubElement(sv,f'{{{NS}}}polyline',{'points':' '.join(f'{x},{y}' for x,y in points),'fill':'none','stroke':color,'stroke-width':str(width)})
def circle(x,y,r,col,width=3.5,fill=None):
 c.setStrokeColor(col);c.setLineWidth(width)
 if fill:c.setFillColor(fill)
 c.circle(x,H-y,r,stroke=1,fill=bool(fill));ET.SubElement(sv,f'{{{NS}}}circle',{'cx':str(x),'cy':str(y),'r':str(r),'fill':fill or 'none','stroke':col,'stroke-width':str(width)})
if MODE=='macro':
 config=[{'index':1,'center':(700,700),'radius':650,'color':COLORS[1]}]
else:
 Z=min((W-100)/glob['width'],(H-430)/glob['height']);BW=glob['width']*Z;BH=glob['height']*Z;BX=(W-BW)/2;BY=H-BH-30
 svg_global=ET.parse(ROOT/'案例插图_锂电池知识图谱/完整全局图/锂电池知识图谱_完整全局图.svg').getroot()
 gb=ET.SubElement(sv,f'{{{NS}}}g',{'data-global-graph':'battery_kg','transform':f'translate({BX} {BY}) scale({Z})'})
 for child in svg_global:
  if child.attrib.get('id') not in ['relationships','nodes']:continue
  cp=copy.deepcopy(child)
  for el in cp.iter():
   if 'id' in el.attrib:el.attrib['id']='global_'+el.attrib['id']
  gb.append(cp)
 config=[{'index':0,'center':(700,700),'radius':680,'focus_id':'30','focus_radius':125,'color':COLORS[0]},
         {'index':2,'center':(3500,700),'radius':680,'focus_id':'1836','focus_radius':115,'color':COLORS[2]},
         {'index':3,'center':(3500,2280),'radius':680,'focus_id':'1888','focus_radius':200,'color':COLORS[3]}]
 for cfg in config:
  n=gn[cfg['focus_id']];fx=BX+n['x']*Z;fy=BY+n['y']*Z;fr=cfg['focus_radius'];lx,ly=cfg['center'];lr=cfg['radius']
  cfg['global_focus']=[fx,fy,fr];theta=math.atan2(ly-fy,lx-fx)
  ends=[]
  for off in [-.47,.47]:ends.append(((fx+fr*math.cos(theta+off),fy+fr*math.sin(theta+off)),(lx-lr*math.cos(theta-off),ly-lr*math.sin(theta-off))))
  pts=[ends[0][0],ends[0][1],ends[1][1],ends[1][0]]
  c.saveState();c.setFillColor(cfg['color']);c.setFillAlpha(.045);p=c.beginPath();p.moveTo(pts[0][0],H-pts[0][1])
  for x,y in pts[1:]:p.lineTo(x,H-y)
  p.close();c.drawPath(p,fill=1,stroke=0);c.restoreState()
  ET.SubElement(sv,f'{{{NS}}}polygon',{'points':' '.join(f'{x},{y}' for x,y in pts),'fill':cfg['color'],'fill-opacity':'.045'})
  for aa,bb in ends:line([aa,bb],cfg['color'],2.7)
  circle(fx,fy,fr,cfg['color'],4.3)
for cfg in config:circle(*cfg['center'],cfg['radius'],cfg['color'],4,'white')
c.showPage();c.save()
if MODE=='macro':
 base_pdf.write_bytes(base_overlay.read_bytes())
else:
 wr=PdfWriter();page=wr.add_blank_page(W*SM,H*SM)
 source_pdf=PdfReader(str(ROOT/'案例插图_锂电池知识图谱/完整全局图/锂电池知识图谱_完整全局图.pdf')).pages[0]
 SO=420/glob['width']*72/25.4
 page.merge_transformed_page(source_pdf,Transformation().scale(SM*Z/SO).translate(BX*SM,(H-BY-BH)*SM),over=True)
 page.merge_page(PdfReader(str(base_overlay)).pages[0]);wr.write(str(base_pdf))
