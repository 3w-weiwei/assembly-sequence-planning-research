from pathlib import Path
import math, json, html
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Reuse the existing embedded illustrations and drawing primitives.
SOURCE=Path(__file__).with_name('build_sequence.py').read_text(encoding='utf-8')
exec(SOURCE[:SOURCE.index('\nd=Diagram()')],globals())
OUT=ROOT/'虎钳装配序列图_表7'/'论文插图版_v3'
OUT.mkdir(exist_ok=True)
NAME='虎钳候选装配关系_论文插图版'
W,H=3400,2390
ATLAS=ROOT/'虎钳装配序列图_表7'/'虎钳装配状态_生图素材_v2.png'
pdfmetrics.registerFont(TTFont('ID','C:/Windows/Fonts/ariali.ttf'))

NODE={
 1:(260,1800,440,300),2:(300,1300,460,300),3:(650,760,350,330),
 4:(730,2130,350,250),5:(1220,2130,350,250),6:(1190,1780,530,300),
 7:(1510,1380,350,300),8:(1840,1020,350,300),9:(2970,1550,470,240),
 10:(2380,730,600,360),11:(3000,860,350,290),12:(2890,420,350,290),
 13:(1750,230,760,410)
}
BADGES={
 1:(110,2010),2:(110,1515),3:(450,965),4:(500,2295),5:(1450,2295),
 6:(1430,1950),7:(1730,1560),8:(2070,1200),9:(3190,1750),
 10:(2280,1000),11:(3200,1060),12:(3100,615),13:(1255,430)
}

def curve(self,start,c1,c2,end,color='#262626',width=3,dashed=False,arrow=True):
 self.c.saveState();self.c.setStrokeColor(color);self.c.setLineWidth(width)
 if dashed:self.c.setDash(12,9)
 p=self.c.beginPath();p.moveTo(start[0],H-start[1]);p.curveTo(c1[0],H-c1[1],c2[0],H-c2[1],end[0],H-end[1])
 self.c.drawPath(p);self.c.restoreState()
 dash=' stroke-dasharray="12 9"' if dashed else ''
 self.svg.append(f'<path d="M{start[0]},{start[1]} C{c1[0]},{c1[1]} {c2[0]},{c2[1]} {end[0]},{end[1]}" fill="none" stroke="{color}" stroke-width="{width}"{dash}/>')
 if arrow:
  x,y=end;ang=math.atan2(y-c2[1],x-c2[0]);length=23;spread=9
  a=(x-length*math.cos(ang)+spread*math.sin(ang),y-length*math.sin(ang)-spread*math.cos(ang))
  b=(x-length*math.cos(ang)-spread*math.sin(ang),y-length*math.sin(ang)+spread*math.cos(ang))
  self.c.setFillColor(color);p=self.c.beginPath();p.moveTo(x,H-y);p.lineTo(a[0],H-a[1]);p.lineTo(b[0],H-b[1]);p.close();self.c.drawPath(p,stroke=0,fill=1)
  self.svg.append(f'<polygon points="{x},{y} {a[0]},{a[1]} {b[0]},{b[1]}" fill="{color}"/>')

def badge(self,idx):
 x,y=BADGES[idx];rx,ry=69,32
 self.c.setFillColor('#FFFFFF');self.c.setStrokeColor('#565656');self.c.setLineWidth(2)
 self.c.ellipse(x-rx,H-y-ry,x+rx,H-y+ry,stroke=1,fill=1)
 self.c.setFont('ID',44);self.c.setFillColor('#303030');self.c.drawCentredString(x,H-y-15,f'S{idx}')
 self.svg.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="white" stroke="#565656" stroke-width="2"/>')
 self.svg.append(f'<text x="{x}" y="{y+15}" text-anchor="middle" font-family="Arial,sans-serif" font-style="italic" font-size="44" fill="#303030">S{idx}</text>')

Diagram.curve=curve;Diagram.badge=badge
d=Diagram();d.svg[0]=f'<svg xmlns="http://www.w3.org/2000/svg" width="340mm" height="239mm" viewBox="0 0 {W} {H}">'
d.c.setTitle('机用虎钳候选装配关系（论文插图版）')

ROUTES={
 (1,2):((260,1625),(270,1570),(285,1530),(300,1470)),
 (2,3):((350,1120),(390,1030),(490,990),(580,945)),
 (4,5):((930,2130),(960,2120),(1000,2120),(1025,2130)),
 (1,6):((490,1800),(660,1750),(760,1750),(900,1780)),
 (5,6):((1220,1978),(1215,1960),(1200,1950),(1195,1945)),
 (6,7):((1330,1610),(1370,1550),(1415,1560),(1450,1540)),
 (7,8):((1640,1210),(1680,1180),(1740,1195),(1780,1190)),
 (6,10):((1470,1810),(2110,1890),(2230,1360),(2310,955)),
 (8,10):((2020,1000),(2080,960),(2060,900),(2080,840)),
 (9,10):((2860,1405),(2790,1210),(2690,1080),(2530,945)),
 (10,11):((2675,730),(2730,710),(2760,760),(2805,810)),
 (11,12):((3000,685),(3010,640),(2960,610),(2910,585)),
 (12,13):((2680,390),(2510,245),(2320,180),(2125,220))
}
assert set(ROUTES)==set(HARD+SOFT_EDGES)
for a,b in HARD+SOFT_EDGES:
 d.curve(*ROUTES[(a,b)],color='#B47852' if (a,b)==(6,7) else '#262626',width=3.2,dashed=(a,b)==(6,7))

# Structural aggregation is deliberately separate from precedence edges:
# a light dashed line without arrow, explained in the external caption.
d.curve((750,570),(930,280),(1190,180),(1370,210),color='#9B9B9B',width=2.2,dashed=True,arrow=False)

for idx,(x,y,w,h) in NODE.items():
 d.asset(14 if idx==13 else idx,x-w/2,y-h/2,w,h)

# Short dashed leaders connect oval step IDs to their illustrations.
LEADERS={
 1:((165,1988),(215,1965),(250,1930),(265,1905)),
 2:((175,1500),(220,1480),(250,1455),(265,1435)),
 3:((510,950),(555,920),(590,930),(610,915)),
 4:((565,2277),(600,2260),(640,2245),(660,2235)),
 5:((1390,2277),(1345,2255),(1325,2240),(1300,2230)),
 6:((1370,1930),(1340,1910),(1320,1895),(1300,1875)),
 7:((1670,1540),(1645,1525),(1620,1510),(1610,1495)),
 8:((2010,1180),(1985,1160),(1960,1150),(1940,1130)),
 9:((3130,1730),(3100,1700),(3090,1685),(3070,1660)),
 10:((2315,970),(2350,960),(2355,930),(2360,905)),
 11:((3140,1040),(3115,1020),(3100,1005),(3080,985)),
 12:((3040,595),(3015,580),(2990,570),(2960,555)),
 13:((1320,420),(1360,410),(1400,390),(1430,375))
}
for idx in range(1,14):
 d.curve(*LEADERS[idx],color='#777777',width=1.8,dashed=True,arrow=False)
 d.badge(idx)
d.save()

(OUT/'图注.txt').write_text('机用虎钳的候选装配关系。椭圆编号S1—S13对应表7，实线箭头表示已有硬约束，S6至S7的棕色虚线箭头表示当前入口策略下的软约束。固定侧子装配通向终态的浅灰色虚线仅表示结构汇总，不构成额外优先约束。短虚线用于关联编号与图像。顶部展示全部步骤完成后的装配结构；其余节点采用部件或局部子装配示意，比例不统一。\n零件与装配状态由生图模型参照CAD截图绘制，不作为真实CAD几何核查证据。完整S6包含活动侧预装附件，独立Accepted记录仅适用于活动钳身本体。\n',encoding='utf-8')
(OUT/'约束核对.json').write_text(json.dumps({'planning_nodes':13,'hard_precedence_edges':HARD,'soft_precedence_edges':SOFT_EDGES,'structure_summary_line':[3,13],'structure_summary_is_precedence':False,'figure_text':[f'S{i}' for i in range(1,14)]},ensure_ascii=False,indent=2),encoding='utf-8')
print(str(OUT/NAME))
