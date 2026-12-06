from pathlib import Path

ROOT_DIR=Path(__file__).resolve().parent.parent
base=Path(__file__).with_name('build_paper_tree.py').read_text(encoding='utf-8')
base=base.replace("'论文插图版_v3'","'规划结果展示版_v4'")
base=base.replace("NAME='虎钳候选装配关系_论文插图版'","NAME='机用虎钳候选装配结果_轻量语义版'")
base=base.replace("d.c.setTitle('机用虎钳候选装配关系（论文插图版）')","d.c.setTitle('机用虎钳候选装配结果（轻量工艺语义）')")

# Reuse every original image except the two color corrections; only layout
# objects are added. Node positions, image sizes, leaders and routes are intact.
asset_extension='''
RECOLORED=OUT/'虎钳装配状态_蓝灰高亮.png'
d.svg.append('<defs><image id="atlas_recolored" width="1254" height="1254" href="data:image/png;base64,'+base64.b64encode(RECOLORED.read_bytes()).decode()+'"/></defs>')
original_asset=Diagram.asset
original_reader=d.reader
recolored_reader=ImageReader(str(RECOLORED))
def semantic_asset(self,idx,x,y,w,h):
 self.reader=recolored_reader if idx in (10,14) else original_reader
 original_asset(self,idx,x,y,w,h)
 if idx in (10,14):self.svg[-1]=self.svg[-1].replace('href="#atlas"','href="#atlas_recolored"')
 self.reader=original_reader
Diagram.asset=semantic_asset
'''
base=base.replace('\nROUTES={',asset_extension+'\nROUTES={')

labels=r'''
SEMANTICS={
 1:('固定钳座','建立基准'),2:('固定侧钳口板','定位/贴合'),
 3:('固定侧紧固螺钉组','旋合紧固'),4:('活动侧钳口板','定位/贴合'),
 5:('活动侧紧固螺钉组','旋合紧固'),6:('活动钳身','导向装入'),
 7:('螺母块','插入/定位'),8:('M10×1专用螺钉','旋合保持'),
 9:('大垫圈','套装/贴靠'),10:('螺杆','插入并旋合'),
 11:('小垫圈','套装/贴靠'),12:('圆环','套装/对正'),13:('销','插入')
}
LABEL_POS={
 1:(205,2023,'start'),2:(340,1528,'start'),3:(550,1030,'start'),
 4:(590,2308,'start'),5:(1540,2308,'start'),6:(1520,1963,'start'),
 7:(1780,1505,'start'),8:(1730,1260,'start'),9:(3090,1763,'end'),
 10:(2370,1115,'start'),11:(3105,1073,'end'),12:(2960,685,'end'),
 13:(1350,490,'start')
}
text_bounds=[]
for idx,(obj,prim) in SEMANTICS.items():
 x,y,anchor=LABEL_POS[idx];s=f'{obj}｜{prim}'
 d.text(x,y,s,36,'#49545B',anchor)
 width=pdfmetrics.stringWidth(s,'CN',36)
 left=x-width if anchor=='end' else x
 assert left>=25 and left+width<W-25
 text_bounds.append((idx,left,y-36,left+width,y))

d.text(1520,2005,'导向界面',29,'#8B959D')
d.text(2370,1157,'轴孔支承 / 螺纹传动',28,'#8B959D')

def swatch(x,y,color):
 d.c.setFillColor(color);d.c.rect(x,H-y-27,27,27,stroke=0,fill=1)
 d.svg.append(f'<rect x="{x}" y="{y}" width="27" height="27" fill="{color}"/>')
swatch(95,105,'#03B4CB')
d.text(170,129,'蓝色：当前步骤引入对象',32,'#667179')
swatch(95,165,'#BEC4C8')
d.text(170,189,'灰色：已装装配上下文',32,'#667179')
d.arrow([(95,238),(145,238)],'#262626',2.6)
d.text(170,251,'实线箭头：候选装配顺序',32,'#667179')
d.arrow([(95,298),(145,298)],'#B47852',2.6,True)
d.text(170,311,'虚线箭头：局部修正关系',32,'#667179')

(OUT/'步骤语义与标签.json').write_text(json.dumps({
 'steps':{f'S{i}':{'object':a,'primitive':b,'label_position':LABEL_POS[i]} for i,(a,b) in SEMANTICS.items()},
 'key_semantics':{'S6':'导向界面','S10':'轴孔支承 / 螺纹传动'},
 'node_geometry_unchanged':True,'precedence_routes_unchanged':True,
 'hard_edges':HARD,'soft_edges':SOFT_EDGES,
 'recolored_illustrations':['S10: 已装大垫圈改灰色','S13: 灰色终态上下文，当前销为蓝色'],
 'label_font_size':36,'step_id_font_size':44
},ensure_ascii=False,indent=2),encoding='utf-8')
'''
base=base.replace('\nd.save()',labels+'\nd.save()')
exec(compile(base,str(Path(__file__)), 'exec'),globals())

caption='机用虎钳的结构化候选装配结果。S1—S13与表7对应，邻近标签简要给出装配对象与原语；仅对S6和S10补充主要装配界面语义。蓝色表示当前步骤引入对象，灰色表示已装组件或局部装配基座。实线箭头表示当前候选的优先关系，S6至S7的棕色虚线箭头表示所记录入口策略下的局部修正关系。固定侧子装配通向终态的浅灰色虚线仅表示结构汇总，不构成额外优先约束；短虚线为编号引线。顶部S13以整机终态呈现，销为当前引入对象。\n零件与状态为参照CAD截图生成的示意，局部图比例不统一。完整S6含活动侧预装附件，独立Accepted记录仅适用于活动钳身本体。\n'
(OUT/'图注.txt').write_text(caption,encoding='utf-8')
print('13 object/primitive labels, 2 secondary semantic labels, compact 4-item legend. Original layout and constraints preserved.')
