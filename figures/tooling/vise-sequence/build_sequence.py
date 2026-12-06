from pathlib import Path
import base64, html, json, math, io
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'虎钳装配序列图_表7'
ATLAS=OUT/'虎钳装配状态_生图素材_v2.png'
NAME='表7_虎钳分层候选装配序列与优先约束'
W,H=3200,2300
UNIT=0.1*72/25.4
INK='#26343D'; GRAY='#66727B'; BLUE='#176A7C'; EDGE='#435664'; SOFT='#BD703F'
pdfmetrics.registerFont(TTFont('CN','C:/Windows/Fonts/simhei.ttf'))
pdfmetrics.registerFont(TTFont('LATIN','C:/Windows/Fonts/arial.ttf'))

# These rectangles are viewport bounds into the untouched generated image.
# The PDF and SVG clip the image at layout time; no raster assets are repainted.
BBOX={
 1:(16,76,306,259), 2:(317,67,622,265), 3:(635,39,940,307),
 4:(960,69,1243,282), 5:(31,384,307,579), 6:(313,371,624,563),
 7:(635,324,939,611), 8:(950,321,1247,612), 9:(26,706,310,841),
 10:(307,647,626,855), 11:(634,622,940,906), 12:(950,620,1244,911),
 13:(9,930,306,1210),14:(306,974,631,1171)
}
NODES={
 1:{'x':300,'y':480,'title':'S1 固定钳座','action':'建立装配基准'},
 2:{'x':900,'y':480,'title':'S2 固定侧钳口板','action':'定位、贴合'},
 3:{'x':1500,'y':480,'title':'S3 固定侧螺钉组','action':'2枚螺钉，旋合紧固'},
 4:{'x':300,'y':1110,'title':'S4 活动侧钳口板','action':'以活动钳身为局部基座'},
 5:{'x':900,'y':1110,'title':'S5 活动侧螺钉组','action':'2枚螺钉，旋合紧固'},
 6:{'x':1500,'y':1110,'title':'S6 活动钳身*','action':'含预装附件，沿导向装入'},
 7:{'x':2100,'y':1110,'title':'S7 螺母块','action':'内部安装、定位'},
 8:{'x':2700,'y':1110,'title':'S8 M10×1专用螺钉','action':'旋合保持'},
 9:{'x':300,'y':1780,'title':'S9 大垫圈','action':'与螺杆预装，套装贴靠'},
 10:{'x':900,'y':1780,'title':'S10 螺杆','action':'轴向装入并旋合'},
 11:{'x':1500,'y':1780,'title':'S11 小垫圈','action':'端部局部：套装、贴靠'},
 12:{'x':2100,'y':1780,'title':'S12 圆环','action':'端部局部：套装、对正'},
 13:{'x':2700,'y':1780,'title':'S13 销','action':'端部局部：横向插入'}
}
HARD=[(1,2),(2,3),(4,5),(1,6),(5,6),(7,8),(6,10),(8,10),(9,10),(10,11),(11,12),(12,13)]
SOFT_EDGES=[(6,7)]
EXPECTED={2:[1],3:[2],5:[4],6:[1,5],7:[6],8:[7],10:[6,8,9],11:[10],12:[11],13:[12]}
assert len(NODES)==13 and len(HARD)==12 and len(SOFT_EDGES)==1
for n in range(1,14):
 assert sorted(a for a,b in HARD+SOFT_EDGES if b==n)==EXPECTED.get(n,[])
assert all(a<b for a,b in HARD+SOFT_EDGES)

class Diagram:
 def __init__(self):
  self.c=canvas.Canvas(str(OUT/(NAME+'.pdf')),pagesize=(W*UNIT,H*UNIT))
  self.c.setTitle('表7 机用虎钳分层候选装配序列与优先约束关系图')
  self.c.scale(UNIT,UNIT)
  self.svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="320mm" height="230mm" viewBox="0 0 {W} {H}">',f'<rect width="{W}" height="{H}" fill="white"/>']
  self.svg.append('<defs><image id="atlas" width="1254" height="1254" href="data:image/png;base64,'+base64.b64encode(ATLAS.read_bytes()).decode()+'"/></defs>')
  self.reader=ImageReader(str(ATLAS))
 def text(self,x,y,s,size=40,color=INK,anchor='start',bold=False):
  self.c.setFillColor(color);self.c.setFont('CN',size)
  if anchor=='middle':self.c.drawCentredString(x,H-y,s)
  elif anchor=='end':self.c.drawRightString(x,H-y,s)
  else:self.c.drawString(x,H-y,s)
  self.svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="Microsoft YaHei,SimHei,sans-serif" font-size="{size}" font-weight="{600 if bold else 400}" fill="{color}">{html.escape(s)}</text>')
 def line(self,points,color=EDGE,width=4,dashed=False):
  self.c.saveState();self.c.setStrokeColor(color);self.c.setLineWidth(width)
  if dashed:self.c.setDash(16,11)
  p=self.c.beginPath();p.moveTo(points[0][0],H-points[0][1])
  for x,y in points[1:]:p.lineTo(x,H-y)
  self.c.drawPath(p);self.c.restoreState()
  attr='stroke-dasharray="16 11"' if dashed else ''
  self.svg.append(f'<polyline points="{" ".join(f"{x},{y}" for x,y in points)}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round" {attr}/>')
 def arrow(self,points,color=EDGE,width=4,dashed=False):
  self.line(points,color,width,dashed)
  x,y=points[-1];x0,y0=points[-2];a=math.atan2(y-y0,x-x0);length=21;spread=8
  sides=[(x-length*math.cos(a)+spread*math.sin(a),y-length*math.sin(a)-spread*math.cos(a)),(x-length*math.cos(a)-spread*math.sin(a),y-length*math.sin(a)+spread*math.cos(a))]
  self.c.setFillColor(color);p=self.c.beginPath();p.moveTo(x,H-y)
  for xx,yy in sides:p.lineTo(xx,H-yy)
  p.close();self.c.drawPath(p,fill=1,stroke=0)
  self.svg.append(f'<polygon points="{x},{y} {sides[0][0]},{sides[0][1]} {sides[1][0]},{sides[1][1]}" fill="{color}"/>')
 def asset(self,idx,x,y,w,h):
  x0,y0,x1,y1=BBOX[idx];bw,bh=x1-x0,y1-y0;sc=min(w/bw,h/bh)
  ww,hh=bw*sc,bh*sc;xx=x+(w-ww)/2;yy=y+(h-hh)/2
  self.c.saveState();p=self.c.beginPath();p.rect(xx,H-yy-hh,ww,hh);self.c.clipPath(p,stroke=0,fill=0)
  self.c.drawImage(self.reader,xx-x0*sc,H-yy-(1254-y0)*sc,1254*sc,1254*sc)
  self.c.restoreState()
  self.svg.append(f'<svg x="{xx}" y="{yy}" width="{ww}" height="{hh}" viewBox="{x0} {y0} {bw} {bh}" overflow="hidden"><use href="#atlas"/></svg>')
 def save(self):
  self.c.showPage();self.c.save();self.svg.append('</svg>')
  (OUT/(NAME+'.svg')).write_text('\n'.join(self.svg),encoding='utf-8')

d=Diagram()
d.text(70,89,'机用虎钳候选装配序列与优先约束',64,bold=True)
d.text(70,153,'13个规划步骤，15个零件实例',39,GRAY)
d.text(70,210,'青蓝色：本步引入组件    浅灰色：已装组件或局部基座',36,GRAY)
d.arrow([(2030,196),(2140,196)],EDGE,4)
d.text(2170,210,'硬约束（12条）',36,GRAY)
d.arrow([(2610,196),(2720,196)],SOFT,4,True)
d.text(2750,210,'软约束（1条）',36,GRAY)
d.line([(70,244),(3130,244)],'#CCD5DB',2)

d.text(70,299,'固定侧装配分支',40,BLUE,bold=True)
d.text(2020,299,'全部步骤完成后的结构',40,BLUE,bold=True)
d.line([(1875,330),(1875,760)],'#DDE3E7',2)
d.asset(14,2000,333,1010,377)
d.text(2505,755,'最终装配结构示意（15实例）',42,INK,'middle')

d.text(70,899,'活动侧预装与主体汇合',40,BLUE,bold=True)
d.text(70,1579,'螺杆预装与端部装配',40,BLUE,bold=True)

routes={
 (1,2):[(547,480),(650,480)],
 (2,3):[(1147,480),(1250,480)],
 (4,5):[(547,1110),(650,1110)],
 (1,6):[(300,775),(300,813),(1500,813),(1500,940)],
 (5,6):[(1147,1110),(1250,1110)],
 (6,7):[(1747,1110),(1850,1110)],
 (7,8):[(2347,1110),(2450,1110)],
 (6,10):[(1500,1410),(1500,1455),(855,1455),(855,1620)],
 (8,10):[(2700,1410),(2700,1520),(945,1520),(945,1620)],
 (9,10):[(547,1780),(650,1780)],
 (10,11):[(1147,1780),(1250,1780)],
 (11,12):[(1747,1780),(1850,1780)],
 (12,13):[(2347,1780),(2450,1780)]
}
for edge in HARD+SOFT_EDGES:
 d.arrow(routes[edge],SOFT if edge in SOFT_EDGES else EDGE,4,edge in SOFT_EDGES)
d.text(1798,1077,'软约束',29,SOFT,'middle')
d.text(1035,797,'固定钳座作为装配基座',30,GRAY,'middle')
d.text(1170,1440,'S6',28,GRAY,'middle')
d.text(1980,1505,'S8',28,GRAY,'middle')

for idx,n in NODES.items():
 x=n['x'];y=n['y']
 d.asset(idx,x-238,y-155,476,310)
 d.text(x,y+227,n['title'],49,INK,'middle',True)
 d.text(x,y+278,n['action'],38,GRAY,'middle')

d.line([(70,2140),(3130,2140)],'#CCD5DB',2)
d.text(70,2192,'* S6含活动侧预装附件；仅活动钳身本体有独立Accepted记录，完整随动集合尚未完成同范围检查。',33,GRAY)
d.text(70,2242,'零件与状态为参考CAD截图生成的示意，局部图比例不统一；箭头仅表示表7列出的优先关系。',33,GRAY)
d.save()

data={'nodes':NODES,'hard_edges':[{'from':f'S{a}','to':f'S{b}'} for a,b in HARD],
      'soft_edges':[{'from':'S6','to':'S7','basis':'当前入口策略下的候选软约束'}],
      'visuals':'AI-generated CAD-like schematic based on supplied vise screenshots',
      'terminal_step_nodes':['S3','S13'],'final_overview':'summarizes all steps; not an extra planning node',
      'image_scale':'local enlargements, not common scale'}
(OUT/'表7_节点与约束.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'图注与使用说明.txt').write_text('机用虎钳的分层候选装配序列与优先约束关系图。\n13个步骤与表7一一对应，12条实线箭头表示已有硬约束，S6至S7的橙色虚线表示当前入口策略下的软约束。青蓝色表示本步引入的组件，浅灰色表示已装组件或局部装配基座。S4—S5为活动侧预装分支，S9为螺杆与大垫圈预装分支，分别在S6和S10参与主体装配。右上方为全部步骤完成后的最终装配结构示意，不是额外的规划节点。\n零件外观和中间状态由内置生图模型参照用户提供的CAD截图生成，不作为真实CAD几何或碰撞核查证据。零件局部图使用不同放大比例。\nS6图示含活动侧预装附件；独立Accepted记录仅适用于活动钳身本体，完整随动集合尚未完成同范围检查。\nSVG中的文字、连线、节点位置可以独立修改，零件图片为内嵌位图。PDF中的文字与连线为矢量对象。\n',encoding='utf-8')
reader=PdfReader(OUT/(NAME+'.pdf'))
assert len(reader.pages)==1
print(json.dumps({'nodes':len(NODES),'hard_edges':len(HARD),'soft_edges':len(SOFT_EDGES),'pdf_pages':len(reader.pages),'saved':str(OUT/NAME)},ensure_ascii=True))
