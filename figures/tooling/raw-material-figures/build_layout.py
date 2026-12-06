from pathlib import Path
import base64, io, json, html
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader

ROOT=Path(__file__).resolve().parent.parent
TMP=ROOT/'.codex-case-layout'
OUT=ROOT/'案例插图_原始材料'
OUT.mkdir(exist_ok=True)
W,H=1800,1640
S=180/1800*72/25.4
BLUE='#285B7A'; INK='#202A31'; GREY='#647078'; LINE='#CED6DC'; ORANGE='#A45A36'
pdfmetrics.registerFont(TTFont('CN','C:/Windows/Fonts/simhei.ttf'))
pdfmetrics.registerFont(TTFont('EN','C:/Windows/Fonts/arial.ttf'))

class Page:
 def __init__(self,name,title,subtitle):
  self.name=name; self.assets=[]
  self.c=canvas.Canvas(str(OUT/(name+'.pdf')),pagesize=(W*S,H*S))
  self.c.setTitle(title); self.c.setAuthor('')
  self.c.scale(S,S)
  self.svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="180mm" height="164mm" viewBox="0 0 {W} {H}"><rect width="1800" height="1640" fill="white"/>']
  self.text(50,64,title,44,bold=True)
  self.text(50,109,subtitle,27,GREY)
  self.line([(50,133),(1750,133)],LINE,2)
 def text(self,x,y,t,size=28,color=INK,bold=False,anchor='start'):
  self.c.setFillColor(color); self.c.setFont('CN',size)
  if anchor=='end':self.c.drawRightString(x,H-y,t)
  elif anchor=='middle':self.c.drawCentredString(x,H-y,t)
  else:self.c.drawString(x,H-y,t)
  self.svg.append(f'<text x="{x}" y="{y}" font-family="Microsoft YaHei,SimHei,sans-serif" font-size="{size}" font-weight="{600 if bold else 400}" fill="{color}" text-anchor="{anchor}">{html.escape(t)}</text>')
 def line(self,pts,color=BLUE,width=2):
  self.c.setStrokeColor(color);self.c.setLineWidth(width)
  p=self.c.beginPath();p.moveTo(pts[0][0],H-pts[0][1])
  for x,y in pts[1:]:p.lineTo(x,H-y)
  self.c.drawPath(p)
  self.svg.append(f'<polyline points="{" ".join(f"{x},{y}" for x,y in pts)}" fill="none" stroke="{color}" stroke-width="{width}"/>')
 def rect(self,x,y,w,h,fill=None,stroke=LINE,width=1.5):
  self.c.setStrokeColor(stroke or '#FFFFFF');self.c.setLineWidth(width)
  if fill:self.c.setFillColor(fill)
  self.c.rect(x,H-y-h,w,h,fill=bool(fill),stroke=bool(stroke))
  self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill or "none"}" stroke="{stroke or "none"}" stroke-width="{width}"/>')
 def dot(self,x,y,r=5,color=ORANGE):
  self.c.setFillColor(color);self.c.circle(x,H-y,r,stroke=0,fill=1)
  self.svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>')
 def image(self,p,x,y,w,h,crop=None,border=False):
  p=Path(p);im=Image.open(p).convert('RGB')
  if crop:im=im.crop(crop)
  iw,ih=im.size;ratio=min(w/iw,h/ih); dw,dh=iw*ratio,ih*ratio
  xx=x+(w-dw)/2;yy=y+(h-dh)/2
  self.c.drawImage(ImageReader(im),xx,H-yy-dh,dw,dh)
  b=io.BytesIO();im.save(b,format='PNG')
  self.svg.append(f'<image x="{xx}" y="{yy}" width="{dw}" height="{dh}" href="data:image/png;base64,{base64.b64encode(b.getvalue()).decode()}"/>')
  if border:self.rect(xx,yy,dw,dh)
  self.assets.append({'source':str(p),'crop_px':crop,'placed':[xx,yy,dw,dh]})
  return xx,yy,dw,dh
 def heading(self,x,y,t):self.text(x,y,t,31,BLUE,True)
 def callout(self,t,x,y,pts,anchor='start',sub=None):
  self.text(x,y,t,29,INK,anchor=anchor)
  if sub:self.text(x,y+36,sub,24,GREY,anchor=anchor)
  self.line(pts,BLUE,2);self.dot(*pts[-1])
 def save(self):
  self.c.showPage();self.c.save()
  self.svg.append('</svg>');(OUT/(self.name+'.svg')).write_text('\n'.join(self.svg),encoding='utf-8')
  (TMP/(self.name+'_sources.json')).write_text(json.dumps(self.assets,ensure_ascii=False,indent=2),encoding='utf-8')

vise=ROOT/'案例原始资料/01虎钳-设计资料/机用虎钳整套图纸'
battery=ROOT/'案例原始资料/02锂电池-产线组装资料/作业指导书'
shots=Path('D:/文档/论文备份/论文终稿/截图')

p=Page('案例一_虎钳原始材料','机用虎钳：原始案例材料','三维装配模型、装配与零件图纸、设计说明书')
p.heading(50,183,'(a) 三维模型与零件标注')
# Source CAD screenshot is cropped only at its surrounding blank margin.
p.image(shots/'虎钳.png',235,223,1330,670,crop=(70,130,1590,900))
def vm(x,y):return (235+(x-70)*1330/1520,223+(y-130)*670/770)
p.callout('钳口板 ×2',55,275,[(205,287),(405,287),vm(548,350)])
p.callout('紧固螺钉 ×4',55,384,[(220,396),(585,396),vm(700,344)],sub='M8×18')
p.callout('螺杆',55,625,[(180,637),(290,637),vm(275,760)])
p.callout('大垫圈',55,760,[(185,772),(340,772),vm(417,777)])
p.callout('专用螺钉',1745,272,[(1620,284),(1420,284),vm(1090,189)],anchor='end')
p.callout('活动钳身',1745,407,[(1600,419),(1470,419),vm(1330,413)],anchor='end')
p.callout('螺母块',1745,548,[(1620,560),(1360,560),vm(1070,577)],anchor='end')
p.callout('销',1745,693,[(1690,705),(1610,705),vm(1514,695)],anchor='end')
p.callout('圆环',1745,813,[(1640,825),(1580,825),vm(1550,778)],anchor='end')
p.callout('固定钳座',700,931,[(840,916),(840,859),vm(970,810)])
p.callout('小垫圈',1365,931,[(1460,916),(1460,866),vm(1450,780)])
p.line([(50,968),(1750,968)],LINE,2)

p.heading(50,1016,'(b) 原始装配图')
p.image(vise/'机用虎钳装配图.png',50,1046,665,444,border=True)
p.text(50,1531,'剖视结构、尺寸、技术要求与物料明细',26,GREY)

p.heading(760,1016,'(c) 零件工作图')
p.image(vise/'螺杆零件工作图.png',760,1050,370,187,border=True)
p.text(760,1273,'螺杆',25,GREY)
p.image(vise/'螺母块零件图.png',812,1300,270,249,border=True)

p.heading(1180,1016,'(d) 说明书与装配要求')
p.image(TMP/'vise_doc-27.png',1180,1050,168,235,border=True)
p.image(TMP/'vise_doc-28.png',1365,1050,168,235,border=True)
p.text(1550,1123,'原始页面',25,GREY)
p.text(1550,1162,'第27–28页',25,GREY)
p.line([(1260,1290),(1260,1315),(1195,1315)],ORANGE,2)
p.heading(1180,1348,'接触面润滑（1.7）')
p.rect(1180,1367,570,56,'#FBF5EF',None)
p.image(TMP/'vise_doc-27.png',1190,1374,550,42,crop=(126,1672,1245,1720))
p.heading(1180,1470,'多螺钉交错、对称拧紧（2.1.3）')
p.rect(1180,1488,570,66,'#FBF5EF',None)
p.image(TMP/'vise_doc-28.png',1190,1496,550,50,crop=(126,526,1290,613))
p.text(50,1604,'原始资料局部展示；零件标注依据装配图明细。',24,GREY)
p.save()

p=Page('案例二_锂电池原始材料','锂电池模组：原始案例材料','三维装配模型、产线工艺文档、代表性工位图')
p.heading(50,183,'(a) 三维模型与部件标注')
p.image(shots/'锂电池.png',285,222,1220,710,crop=(290,75,1615,890))
# Keep the exact containment transform used by image().
scale=min(1220/1325,710/815);ox=285+(1220-1325*scale)/2;oy=222
def bm(x,y):return (ox+(x-290)*scale,oy+(y-75)*scale)
p.callout('端板 ×2',55,333,[(200,345),(335,345),bm(342,370)])
p.callout('绝缘板 ×2',55,489,[(220,501),(345,501),bm(426,430)])
p.callout('侧板 ×2',55,692,[(200,704),(450,704),bm(640,555)])
p.callout('线束隔离板 ×1',1745,270,[(1550,282),(1290,282),bm(1040,155)],anchor='end')
p.callout('电芯 ×11',1745,512,[(1620,524),(1475,524),bm(1150,535)],anchor='end')
p.callout('底板 ×1',1745,842,[(1620,854),(1320,854),bm(985,820)],anchor='end')
p.text(50,951,'部件构成：11电芯、2绝缘板、2端板、2侧板、1底板、1线束隔离板。',27,GREY)
p.line([(50,980),(1750,980)],LINE,2)

p.heading(50,1029,'(b) 原始工艺文档与关键描述')
p.image(TMP/'battery_doc-2.png',55,1060,188,270,border=True)
p.image(TMP/'battery_doc-1.png',104,1110,188,270,border=True)
p.text(55,1432,'工艺文档（共3页）',25,GREY)
p.text(330,1101,'工序4  电芯堆叠组装',28,INK,True)
p.text(330,1142,'排列、堆叠并通过涂胶固定',25,GREY)
p.text(330,1211,'工序6  端板与侧板焊接',28,INK,True)
p.text(330,1252,'侧板贴合、夹紧与焊接',25,GREY)
p.text(330,1321,'工序9  底板组装',28,INK,True)
p.text(330,1362,'底板清洗涂胶后与模组压合',25,GREY)
p.text(330,1431,'工序10  线束隔离板组装',28,INK,True)
p.text(330,1472,'视觉定位后放置并焊接',25,GREY)
p.line([(266,1268),(309,1268),(309,1129),(323,1129)],ORANGE,2);p.dot(266,1268)
p.rect(129,1238,137,65,fill=None,stroke=ORANGE,width=2)
p.text(55,1535,'右侧文字为源工艺描述的简要摘录',23,GREY)

p.heading(830,1029,'(c) 作业指导书中的工位图')
for i,(step,title) in enumerate([(4,'工序4  电芯堆叠'),(6,'工序6  端板与侧板焊接'),(9,'工序9  底板压合'),(10,'工序10  线束隔离板组装')]):
 x=830+(i%2)*474;y=1061+(i//2)*257
 p.image(battery/f'step{step}.png',x,y,446,211,border=True)
 p.text(x,y+244,title,25,INK)
p.text(50,1604,'工位图为原始作业指导书中的CAD示意截图。',24,GREY)
p.save()

# Keep the source inventory separate from manuscript artwork.
(OUT/'材料来源与使用说明.txt').write_text('两张图均使用用户提供的三维模型截图和项目中的真实原始资料。\n仅裁切空白边缘或截取说明书条款，未补绘产品零件、图纸、工位设备或文档内容。\n虎钳：模型使用虎钳.png；装配图、螺杆零件工作图、螺母块零件图；设计说明书第27和28页。\n锂电池：模型使用锂电池.png；工艺文档第1和2页缩略图；作业指导书step4、step6、step9、step10。\n锂电池页的文字为原始工艺描述的概括。\nSVG内嵌全部源图片，标注文字和引线可单独修改。PDF文字和引线为矢量对象。\n排版尺寸为180×164 mm，PNG导出分辨率为600 dpi。\n',encoding='utf-8')
print('Created two source-material layouts.')
