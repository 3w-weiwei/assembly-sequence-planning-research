from pathlib import Path
import json,base64,html,math,hashlib
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader

ROOT=Path(__file__).resolve().parent.parent
TMP=ROOT/'.codex-battery-sequence'
OUT=ROOT/'锂电池装配序列图_表9'
ASSETS=OUT/'CAD阶段素材'
NAME='锂电池模组_结构化候选装配结果'
W,H=3400,2200;UNIT=.1*72/25.4
INK='#303B43';GRAY='#68747D';SECONDARY='#89959D';BLUE='#00B6D0'
audit=json.loads((TMP/'cad_audit.json').read_text(encoding='utf-8'))
render_meta=json.loads((TMP/'render_metadata.json').read_text(encoding='utf-8'))
renders={r['step']:r for r in render_meta if not r['ghost']}
assert len(renders)==6
assert len({json.dumps(r['camera'],sort_keys=True) for r in renders.values()})==1
for s in audit['steps']:
 assert renders[s['id']]['visible']==s['visible_ids']
 assert renders[s['id']]['highlighted']==s['new_ids']
pdfmetrics.registerFont(TTFont('CN','C:/Windows/Fonts/simhei.ttf'))
pdfmetrics.registerFont(TTFont('ID','C:/Windows/Fonts/ariali.ttf'))

class Figure:
 def __init__(self):
  self.c=canvas.Canvas(str(OUT/(NAME+'.pdf')),pagesize=(W*UNIT,H*UNIT))
  self.c.setTitle('锂电池模组结构化候选装配序列及步骤工艺语义')
  self.c.scale(UNIT,UNIT)
  self.svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="340mm" height="220mm" viewBox="0 0 {W} {H}">',
   '<title>锂电池模组结构化候选装配序列及步骤工艺语义</title>',
   '<desc>Six CAD assembly states from the same STEP model; 19 instances, 5 source-supported hard precedence edges. Static completed positions only. GeoGate: NotTriggered.</desc>',
   f'<rect width="{W}" height="{H}" fill="white"/>']
  self.readers={}
  self.svg.append('<defs>')
  for i in range(1,7):
   p=ASSETS/f'S{i}_完成位姿.png';self.readers[i]=ImageReader(str(p))
   self.svg.append(f'<image id="cad_S{i}" width="1800" height="1200" href="data:image/png;base64,{base64.b64encode(p.read_bytes()).decode()}"/>')
  self.svg.append('</defs>')
 def text(self,x,y,t,size=40,color=INK,anchor='start'):
  self.c.setFillColor(color);self.c.setFont('CN',size)
  if anchor=='end':self.c.drawRightString(x,H-y,t)
  elif anchor=='middle':self.c.drawCentredString(x,H-y,t)
  else:self.c.drawString(x,H-y,t)
  self.svg.append(f'<text x="{x}" y="{y}" font-family="Microsoft YaHei,SimHei,sans-serif" font-size="{size}" fill="{color}" text-anchor="{anchor}">{html.escape(t)}</text>')
 def swatch(self,x,y,color):
  self.c.setFillColor(color);self.c.rect(x,H-y-28,28,28,stroke=0,fill=1)
  self.svg.append(f'<rect x="{x}" y="{y}" width="28" height="28" fill="{color}"/>')
 def arrow(self,start,c1,c2,end,width=3.2):
  self.c.setStrokeColor('#262626');self.c.setLineWidth(width)
  p=self.c.beginPath();p.moveTo(start[0],H-start[1]);p.curveTo(c1[0],H-c1[1],c2[0],H-c2[1],end[0],H-end[1]);self.c.drawPath(p)
  self.svg.append(f'<path d="M{start[0]},{start[1]} C{c1[0]},{c1[1]} {c2[0]},{c2[1]} {end[0]},{end[1]}" fill="none" stroke="#262626" stroke-width="{width}"/>')
  x,y=end;angle=math.atan2(y-c2[1],x-c2[0]);length=25;spread=9
  a=(x-length*math.cos(angle)+spread*math.sin(angle),y-length*math.sin(angle)-spread*math.cos(angle))
  b=(x-length*math.cos(angle)-spread*math.sin(angle),y-length*math.sin(angle)+spread*math.cos(angle))
  self.c.setFillColor('#262626');p=self.c.beginPath();p.moveTo(x,H-y);p.lineTo(a[0],H-a[1]);p.lineTo(b[0],H-b[1]);p.close();self.c.drawPath(p,stroke=0,fill=1)
  self.svg.append(f'<polygon points="{x},{y} {a[0]},{a[1]} {b[0]},{b[1]}" fill="#262626"/>')
 def badge(self,i,x,y):
  rx,ry=78,37
  self.c.setStrokeColor('#565656');self.c.setFillColor('white');self.c.setLineWidth(2)
  self.c.ellipse(x-rx,H-y-ry,x+rx,H-y+ry,stroke=1,fill=1)
  self.c.setFont('ID',52);self.c.setFillColor('#303030');self.c.drawCentredString(x,H-y-18,f'S{i}')
  self.svg.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="white" stroke="#565656" stroke-width="2"/>')
  self.svg.append(f'<text x="{x}" y="{y+18}" text-anchor="middle" font-family="Arial,sans-serif" font-size="52" font-style="italic" fill="#303030">S{i}</text>')
 def asset(self,i,cx,y):
  # Identical crop, camera, world scale and destination size for all six states.
  x0,y0,bw,bh=200,60,1400,1090
  ww=860;sc=ww/bw;hh=bh*sc;xx=cx-ww/2;yy=y
  self.c.saveState();p=self.c.beginPath();p.rect(xx,H-yy-hh,ww,hh);self.c.clipPath(p,stroke=0,fill=0)
  self.c.drawImage(self.readers[i],xx-x0*sc,H-yy-(1200-y0)*sc,1800*sc,1200*sc)
  self.c.restoreState()
  s=audit['steps'][i-1]
  self.svg.append(f'<g id="stage-S{i}" data-new-instances="{len(s["new_ids"])}" data-cumulative-instances="{s["cumulative_count"]}" data-new-part-ids="{" ".join(s["new_ids"])}"><svg x="{xx}" y="{yy}" width="{ww}" height="{hh}" viewBox="{x0} {y0} {bw} {bh}" overflow="hidden"><use href="#cad_S{i}"/></svg></g>')
 def save(self):
  self.c.showPage();self.c.save();self.svg.append('</svg>')
  (OUT/(NAME+'.svg')).write_text('\n'.join(self.svg),encoding='utf-8')

f=Figure()
# Compact legend and result summary occupy the existing top margin only.
f.swatch(105,66,BLUE);f.text(165,92,'青蓝色：当前步骤引入组件',36,GRAY)
f.swatch(105,126,'#A9AEB3');f.text(165,152,'灰色：已装配上下文',36,GRAY)
f.arrow((105,198),(125,198),(155,198),(175,198),2.8)
f.text(205,212,'来源支持的装配优先关系',36,GRAY)
f.text(2180,92,'候选结果：6 steps｜5 hard edges｜19/19 instances',34,GRAY)
f.text(2180,152,'未决信息：G1—G7预登记并保留',34,GRAY)
f.text(2180,212,'GeoGate：NotTriggered',34,GRAY)

centers={1:550,2:1650,3:2750,4:2750,5:1650,6:550}
image_y={1:260,2:260,3:260,4:1250,5:1250,6:1250}
label_y={i:(1000 if i<=3 else 1990) for i in range(1,7)}
for i in range(1,7):
 cx=centers[i];f.asset(i,cx,image_y[i]);y=label_y[i];s=audit['steps'][i-1]
 f.badge(i,cx-350,y)
 f.text(cx-250,y+16,f'{s["object"]}｜{s["primitive"]}',42)
 f.text(cx+385,y+74,f'{s["source"]}，{len(s["new_ids"])}实例',31,SECONDARY,'end')

# Exactly five source-supported precedence arrows. No feedback or soft edges.
paths=[
 ((1005,595),(1060,585),(1130,585),(1195,595)),
 ((2105,595),(2160,585),(2230,585),(2295,595)),
 ((3205,640),(3370,760),(3370,1390),(3205,1580)),
 ((2295,1585),(2230,1595),(2160,1595),(2105,1585)),
 ((1195,1585),(1130,1595),(1060,1595),(1005,1585))
]
for edge,route in zip(audit['edges'],paths):
 f.svg.append(f'<g data-precedence="{edge["from"]}-{edge["to"]}" data-strength="hard">');f.arrow(*route);f.svg.append('</g>')
f.text(2500,2064,'侧板—端板候选连接区域',31,SECONDARY)
f.text(2500,2110,'侧板取放、夹紧与焊接能力',29,'#949EA6')
f.text(1400,2064,'清洗、涂胶后压合',31,SECONDARY)
f.save()

audit['rendering']={
 'method':'native CAD mesh rendering, Three.js WebGL orthographic',
 'synthetic_image_generation':False,
 'same_camera_and_scale_verified':True,
 'finished_part_poses_unchanged':True,
 'formal_assets':[f'S{i}_完成位姿.png' for i in range(1,7)],
 'formal_context_opacity':1,'common_crop':[200,60,1400,1090],
 'separate_instances_retained':True,
 'hidden_surface_note':'Opposite end/side components can be partly occluded in the single fixed CAD view; they remain independent highlighted instances. No displacement or exploded motion is introduced.',
 'camera':renders['S1']['camera'],
 'mesh_file_sha256':hashlib.sha256(Path(audit['geometry_source']).read_bytes()).hexdigest()
}
audit['visual_labels']=[f'{s["id"]} {s["object"]}｜{s["primitive"]}' for s in audit['steps']]
audit['primitive_note']='S5原始枚举press_fit在本案例按源文档解释为压合组装，不推断机械过盈；其余中文原语依照用户给定表9内容。'
(OUT/'数据核查记录.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
lines=[
 '锂电池模组候选装配结果图：数据核查说明',
 '',
 '1. 六步与引入实例：',
 'S1 电芯实例组｜顺序堆叠；P4；11实例；累计11。',
 'S2 绝缘板｜定位/贴合；P5；2实例；累计13。',
 'S3 端板｜定位/贴合；P5；2实例；累计15。',
 'S4 侧板｜贴合并焊接；P6；2实例；累计17。',
 'S5 底板｜压合组装；P9；1实例；累计18。',
 'S6 线束隔离板｜定位并激光焊接；P10；1实例；累计19。',
 '',
 '2. 六步实例组与原始六步计划的parts逐一一致；并集19、无重复引入。S2/S3均源于P5，绝缘板先、端板后。',
 '3. 图中只有S1→S2→S3→S4→S5→S6五条硬优先边，与原始计划来源和强度一致；图例箭头不计入关系边。没有软约束或几何反馈箭头。',
 '4. 六张素材均由同一STEP对应的19个CAD网格实例渲染。工作区STEP与viewer源STEP的SHA-256完全一致；每个网格的包围盒与其归档实例匹配，最大差'+f'{max(r["bbox_error_mm"] for r in audit["instance_checks"]):.3g}'+' mm。',
 '5. 六张图使用完全相同的正交相机、光照、缩放和裁切。新引入实例为青蓝色，其他已装实例为灰色；两个绝缘板、两个端板、两个侧板均保留独立对象。背侧部件在单一固定视角中可能局部遮挡，没有合并或删除。',
 '6. 工艺原语逐项对应本次指定表9文本。S5的原始press_fit枚举仅按源工艺解释为压合组装，图中不写过盈装配。',
 '7. GeoGate未执行，六步均为NotTriggered。G1—G7为预登记并继续保留的未决信息；不写成门控新增。',
 '8. 图中未添加焊缝、焊接/激光轨迹、夹紧力、胶量、压合力等精确执行参数，也没有Accepted或几何通过结论。STEP完成位姿仅用于静态状态展示。',
 '',
 '源STEP SHA-256：'+audit['step_sha256'],
 '本文图展示既有工艺约束的统一候选表达，不声称重新发现最优生产顺序。',
 'SVG中的编号、语义标签、图例和箭头均可编辑；CAD阶段素材为内嵌位图，原始PNG同时交付。'
]
(OUT/'数据核查说明.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
(OUT/'图注.txt').write_text('锂电池模组结构化候选装配序列及步骤工艺语义。六个CAD阶段按STEP实例集合递进显示，青蓝色表示当前步骤新引入组件，灰色表示已有装配上下文；黑色实线箭头表示来源支持的硬优先关系。S2和S3均来自P5，并按其已知内部动作顺序拆分；S4、S5的次级标签分别给出候选连接区域与压合工艺语义。六步覆盖19个独立实例。完成位姿的静态渲染不代表路径通过验证，GeoGate均为NotTriggered，G1—G7预登记未决信息继续保留。\n',encoding='utf-8')
print('Formal figure saved. Six CAD stages and five hard edges verified.')
