from pathlib import Path
import math, json, hashlib
import numpy as np

# Reuse native PDF/SVG primitives, without running the superseded composition.
helper=Path(__file__).with_name('build_kg_figure.py').read_text(encoding='utf-8')
exec(helper.split('POS=global_positions()')[0])
OUT=ROOT/'案例插图_虎钳知识图谱/最终版'
OUT.mkdir(exist_ok=True)
W,H=3000,1900
S=210/W*72/25.4
COLORS=['#477EAA','#B48343','#4C918A','#9474AE']
TINTS=['#F8FBFE','#FEFCF7','#F7FCFB','#FBF9FD']

def ring(p,x,y,r,color,width=3,fill=None):
 p.c.setStrokeColor(color);p.c.setLineWidth(width)
 if fill:p.c.setFillColor(fill)
 p.c.circle(x,H-y,r,stroke=1,fill=bool(fill))
 p.svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill or "none"}" stroke="{color}" stroke-width="{width}"/>')

# Keep the informative product, source and process layers; omit all Face leaves.
selected=set()
for k,n in N.items():
 labels=set(n['labels']);pr=n['props']
 if labels&{'Product','Assembly','StepFile','StepComponent','Image','Parameter','JointType','Doc','Chunk','Step','Action','Equipment'}:
  selected.add(k)
 elif 'Part' in labels and ('bom_item' in pr or 'topo_face_count' in pr):selected.add(k)
selected.update(['2004','2005','2006','2013','2014','2015','2034','2035','2036'])
se=[e for e in E if e['source'] in selected and e['target'] in selected]
assert all('Face' not in N[k]['labels'] for k in selected)

G1=['1949','2294','2300','2297','2302']
G2=['2313','2315','1961','2314']
G3=['2310','2311','1793','2326']
G4=['2013','2015','2014','1966','1964']
foci=[(1755,790,110),(2140,800,110),(1755,1195,105),(2140,1200,110)]
lenses=[(1290,430,275),(2660,430,275),(1290,1470,275),(2660,1470,275)]
anchors={
 '1949':(1760,785),'2294':(1690,735),'2297':(1800,720),'2300':(1690,850),'2302':(1820,850),
 '2313':(2130,790),'2315':(2200,740),'1961':(2200,850),'2314':(2070,850),
 '2310':(1700,1150),'2311':(1810,1150),'1793':(1810,1240),'2326':(1690,1240),
 '2013':(2080,1140),'2015':(2180,1140),'2014':(2210,1230),'1966':(2120,1260),'1964':(2060,1220),
}
ids=sorted(selected,key=int);ix={k:i for i,k in enumerate(ids)}
rng=np.random.default_rng(20261011)
goals=[]
for k in ids:
 n=N[k]
 if category(n)=='open' or set(n['labels'])&{'Doc','Chunk','Step','Action','Equipment'}:goals.append((2100,1130))
 elif 'topo_face_count' in n['props'] or set(n['labels'])&{'Product','StepComponent','StepFile'}:goals.append((1830,1080))
 else:goals.append((1870,850))
goals=np.array(goals,dtype=float)
xy=goals+rng.normal(0,100,(len(ids),2))
for k,v in anchors.items():xy[ix[k]]=v
fixed=np.array([ix[k] for k in anchors])
edges=[(ix[e['source']],ix[e['target']]) for e in se if e['source']!=e['target']]
aa=np.array([a for a,b in edges]);bb=np.array([b for a,b in edges])
for _ in range(300):
 delta=xy[:,None,:]-xy[None,:,:];ds=(delta*delta).sum(axis=2)+90
 force=np.sum(delta*(100/ds)[:,:,None],axis=1)
 dd=xy[bb]-xy[aa];dist=np.sqrt((dd*dd).sum(axis=1))+1e-6
 attr=dd*((dist-85)/dist*.025)[:,None]
 np.add.at(force,aa,attr);np.add.at(force,bb,-attr)
 force+=(goals-xy)*.022
 # Soft oval boundary, never a rectangular clamp.
 center=np.array([1940,1000]);ell=(xy-center)/np.array([390,400])
 outside=np.maximum(0,np.sqrt((ell*ell).sum(axis=1))-1)
 force-=(xy-center)*outside[:,None]*.15
 force[fixed]=0;norm=np.sqrt((force*force).sum(axis=1))+1e-8
 xy+=force*np.minimum(1,4/norm)[:,None]
pos={k:tuple(xy[ix[k]]) for k in ids}

p=Drawing('虎钳_原始材料与知识图谱_四处局部放大')
p.svg[0]=f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="133mm" viewBox="0 0 {W} {H}"><rect width="3000" height="1900" fill="white"/>'
p.text(50,75,'机用虎钳：原始材料与知识图谱',49,INK,bold=True)
p.text(50,126,'原始素材与代表性子图对应展示',34,GREY)
p.line([(50,151),(2950,151)],LIGHT,1.6)

# Magnification guides, between actual overview selections and enlarged views.
for (fx,fy,fr),(lx,ly,lr),col in zip(foci,lenses,COLORS):
 dx=lx-fx;dy=ly-fy;theta=math.atan2(dy,dx)
 for off in [-.48,.48]:
  a=(fx+fr*math.cos(theta+off),fy+fr*math.sin(theta+off))
  b=(lx-lr*math.cos(theta-off),ly-lr*math.sin(theta-off))
  p.line([a,b],col,2)

# Left: exactly the single-page raw-case image delivered previously.
p.heading(50,489,'原始案例材料')
p.legacy(50,540,850,775,border=True)
z=850/1800
raw_boxes=[(235,223,1565,893),(760,1050,1130,1237),(1180,1050,1750,1554)]
for (x0,y0,x1,y1),col in zip(raw_boxes,[COLORS[0],COLORS[1],COLORS[3]]):
 p.rect(50+x0*z,540+y0*z,(x1-x0)*z,(y1-y0)*z,None,col,3.1)
p.text(50+235*z,540+223*z-14,'① / ③',29,COLORS[0])
p.text(50+760*z,540+1050*z-14,'②',29,COLORS[1])
p.text(50+1180*z,540+1050*z-14,'④',29,COLORS[3])

# Center of the right-hand composition: a real, induced graph, without Face fans.
p.text(1935,543,'知识图谱主体概览',38,BLUE,'middle',True)
p.text(1935,588,'省略Face叶节点',31,GREY,'middle')
for e in se:
 a,b=pos[e['source']],pos[e['target']]
 if e['source']==e['target']:
  ring(p,a[0]+4,a[1]-4,4,'#CFD9E0',.7)
 else:p.line([a,b],'#CCD9E2',1.15)
highlight=set(G1+G2+G3+G4)
for k in ids:
 cat=category(N[k]);rad=7 if k in highlight else 4.5
 p.circle(*pos[k],rad,PAL[cat][1])
for j,((x,y,r),col) in enumerate(zip(foci,COLORS),1):
 ring(p,x,y,r,col,3)
 p.label(x-r+15,y-r-12,str(j),31,col)

# Source-to-subgraph leaders share the colors of their selection and zoom.
leaders=[
 ([(789,760),(950,760),(950,790),(1645,790)],COLORS[0]),
 ([(409,1080),(398,1080),(398,1340),(930,1340),(930,1010),(2140,1010),(2140,910)],COLORS[1]),
 ([(789,945),(960,945),(960,1195),(1650,1195)],COLORS[2]),
 ([(876,1160),(980,1160),(980,1080),(2140,1080),(2140,1090)],COLORS[3]),
]
for pts,col in leaders:
 p.line(pts,col,2.7)
 p.circle(*pts[0],5,col)
 p.circle(*pts[-1],5,col)

for (x,y,r),col,tint in zip(lenses,COLORS,TINTS):ring(p,x,y,r,col,3.2,tint)

def cnode(k,x,y,r,lines,size=38,image_crop=None):
 n=N[k];fill,stroke=PAL[category(n)]
 ring(p,x,y,r,stroke,2.3,fill)
 if image_crop:
  # Circular node containing a genuine drawing crop from the existing raw plate.
  clipid=f'clip_{k}_{len(p.spec["nodes"])}'
  sx,sy=r*1.8,r*1.4
  im=Image.open(SOURCE).convert('RGB');iw,ih=im.size
  a,b,c,d=image_crop;im=im.crop((round(a*iw/1800),round(b*ih/1640),round(c*iw/1800),round(d*ih/1640)))
  stream=io.BytesIO();im.save(stream,format='PNG')
  p.c.saveState();path=p.c.beginPath();path.circle(x,H-y,r-3);p.c.clipPath(path,stroke=0)
  p.c.drawImage(ImageReader(im),x-r+4,H-y-r+4,2*r-8,2*r-8,preserveAspectRatio=True,anchor='c');p.c.restoreState()
  p.svg.append(f'<defs><clipPath id="{clipid}"><circle cx="{x}" cy="{y}" r="{r-3}"/></clipPath></defs><image x="{x-r+4}" y="{y-r+4}" width="{2*r-8}" height="{2*r-8}" preserveAspectRatio="xMidYMid meet" clip-path="url(#{clipid})" href="data:image/png;base64,{base64.b64encode(stream.getvalue()).decode()}"/>')
  p.text(x,y+r+40,lines[0],32,INK,'middle')
 else:
  first=y-(len(lines)-1)*size*.53+size*.34
  for i,t in enumerate(lines):p.text(x,first+i*size*1.06,t,size,INK,'middle')
 p.spec['nodes'].append({'id':n['id'],'alias':lines,'display':'circle','position':[x,y,r]})
 return (x,y,r)

def ce(a,t,b,coords,label=None,at=None):
 ax,ay,ar=coords[a];bx,by,br=coords[b]
 dx=bx-ax;dy=by-ay;dd=math.hypot(dx,dy);ux,uy=dx/dd,dy/dd
 pts=[(ax+ux*ar,ay+uy*ar),(bx-ux*br,by-uy*br)]
 p.edge(a,t,b,pts,None)
 if label:p.label(*(at or ((ax+bx)/2,(ay+by)/2-15)),label,28,GREY)

# 1. Product structure: all four relationships really are HAS_COMPONENT.
p.text(1290,224,'① 产品与零件构成',38,COLORS[0],'middle',True)
p.text(1290,273,'HAS_COMPONENT',28,GREY,'middle')
c1={'1949':(1290,365,72),'2294':(1110,450,62),'2300':(1470,450,62),'2297':(1200,590,62),'2302':(1380,590,62)}
for k in G1[1:]:ce('1949','HAS_COMPONENT',k,c1)
for k,lines in [('1949',['机用','虎钳']),('2294',['固定','钳座']),('2300',['活动','钳身']),('2297',['螺母块']),('2302',['钳口板'])]:cnode(k,*c1[k],lines)

# 2. Drawing semantics: the Image node reuses the actual screw drawing screenshot.
p.text(2660,224,'② 图纸语义',38,COLORS[1],'middle',True)
c2={'2313':(2540,415,66),'2315':(2755,320,74),'1961':(2755,560,65),'2314':(2530,590,61)}
ce('2313','FROM_SOURCE','2315',c2,'来源',(2650,345))
ce('2313','JOINED_BY','1961',c2,'连接',(2655,490))
ce('2313','MAPS_TO','2314',c2,'映射',(2455,520))
cnode('2313',*c2['2313'],['螺杆'])
cnode('2315',*c2['2315'],['工作图'],image_crop=(760,1050,1130,1237))
cnode('1961',*c2['1961'],['螺纹','传动副'])
cnode('2314',*c2['2314'],['STEP','组件'],34)

# 3. Semantic identity and CAD identity map to the same actual STEP component.
p.text(1290,1264,'③ 语义与STEP实例映射',37,COLORS[2],'middle',True)
c3={'2310':(1145,1405,72),'2311':(1400,1405,72),'1793':(1400,1610,65),'2326':(1150,1610,65)}
ce('2310','MAPS_TO','2311',c3,'映射',(1272,1370))
ce('1793','MAPS_TO','2311',c3,'映射',(1490,1515))
ce('2326','CONTAINS','2311',c3,'包含',(1260,1505))
cnode('2310',*c3['2310'],['专用','螺钉'])
cnode('2311',*c3['2311'],['螺钉','实例'])
cnode('1793',*c3['1793'],['CAD','螺钉'])
cnode('2326',*c3['2326'],['STEP','文件'])

# 4. A compact provenance example for the source document's lubrication rule.
p.text(2660,1264,'④ 说明书规则与来源',37,COLORS[3],'middle',True)
c4={'2013':(2525,1400,68),'2015':(2765,1415,65),'2014':(2800,1590,65),'1966':(2590,1635,65),'1964':(2475,1560,62)}
ce('2013','HAS_OPEN_CLAIM','2015',c4,'规则',(2650,1360))
ce('2015','CLAIM_TARGET','2014',c4)
ce('2015','FROM_SOURCE','1966',c4,'来源',(2663,1525))
ce('1964','CONTAINS','1966',c4)
cnode('2013',*c4['2013'],['相对运动','的零件'],31)
cnode('2015',*c4['2015'],['润滑','要求'])
cnode('2014',*c4['2014'],['润滑油','（脂）'],34)
cnode('1966',*c4['1966'],['条款','文本'])
cnode('1964',*c4['1964'],['说明书'],35)

p.line([(50,1790),(2950,1790)],LIGHT,1.6)
legend=[('product','产品 / 零件'),('source','图纸 / 文档 / STEP组件'),('parameter','参数 / 连接'),('process','工序 / 动作 / 工具'),('open','开放实体 / 规则')]
xx=50
for cat,title in legend:
 p.circle(xx+12,1833,10,PAL[cat][0],PAL[cat][1],2)
 p.text(xx+36,1845,title,31,GREY)
 xx+=590
p.text(50,1890,'框线和引线对应原始素材；放大图仅显示代表性节点与关系，全部连接均可在数据库中核对。',27,GREY)
p.save()

audit={'database':DATA['database'],'read_only_snapshot_time_utc':DATA['exported_at_utc'],
 'database_total_nodes':len(N),'database_total_relationships':len(E),
 'overview_displayed_nodes':len(ids),'overview_displayed_relationships':len(se),
 'omitted':'All Face leaves, isolated ontology definitions, and nonselected general document entities.',
 'overview_ids':[N[k]['id'] for k in ids],
 'overview_edges':[e['id'] for e in se],
 'zoom_nodes':p.spec['nodes'],'zoom_edges':p.spec['edges'],
 'source_plate':str(SOURCE),'source_plate_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
 'relationship_display_aliases':{'来源':'FROM_SOURCE','映射':'MAPS_TO','连接':'JOINED_BY','包含':'CONTAINS','规则':'HAS_OPEN_CLAIM'},
 'scope':'Vise only. No database modifications.',
}
(OUT/'数据核对与来源.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'图注与使用说明.txt').write_text(f'建议图注：机用虎钳原始素材与知识图谱的对应关系。左侧沿用已整理的原始案例材料；右侧为省略Face叶节点后的代表性知识图谱及四处局部放大，依次展示产品与零件构成、图纸语义、语义零件与STEP实例映射、说明书规则与来源追溯。同色框线和引线表示素材与子图的对应关系。\n\n主体概览显示{len(ids)}个实际节点和{len(se)}条实际关系。全部Face叶节点、本体定义节点及非选取的一般文档实体不显示。数据库原始快照为2136节点、2249关系。\n局部放大中的节点与边均逐条核验。放大区使用必要简称，语义/CAD等角色说明仅用于显示。图纸图片仍从此前的原始材料整页图中裁切。\n原始材料到图谱的彩色引线是说明性对应标注，不是新增图谱边。\n尺寸210×133 mm；PNG为600 dpi；PDF和SVG中的图谱、标注、节点和引线保留为独立矢量对象。\n',encoding='utf-8')
print('Created confirmed four-zoom composition with',len(ids),'overview nodes,',len(se),'overview edges,',len(p.spec['nodes']),'zoom node displays and',len(p.spec['edges']),'validated zoom edges.')
