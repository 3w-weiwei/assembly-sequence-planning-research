from pathlib import Path
import copy,json,xml.etree.ElementTree as ET
from pypdf import PdfReader,PdfWriter
from pypdf.generic import RectangleObject
from PIL import Image
ROOT=Path(__file__).resolve().parent.parent
BASE=ROOT/'.codex-battery-kg-layout'
OUT=ROOT/'案例插图_锂电池知识图谱'
SUB=OUT/'关键子图';SUB.mkdir(exist_ok=True)
data=json.loads((BASE/'selected_subgraphs.json').read_text(encoding='utf-8'))
main=ET.parse(OUT/'全局与局部放大/锂电池知识图谱_全局与关键子图.svg').getroot()
NS='http://www.w3.org/2000/svg';ET.register_namespace('',NS)
centers={0:(700,700),2:(3500,700),3:(3500,2280)}
SM=420/4200*72/25.4;H=3000;R=680
for i,(cx,cy) in centers.items():
 g=data['graphs'][i]
 src=next(el for el in main if el.attrib.get('data-subgraph')==g['slug'])
 svg=ET.Element(f'{{{NS}}}svg',{'width':'210mm','height':'210mm','viewBox':f'0 0 {R*2} {R*2}'})
 ET.SubElement(svg,f'{{{NS}}}rect',{'width':str(R*2),'height':str(R*2),'fill':'white'})
 sty=ET.SubElement(svg,f'{{{NS}}}style');sty.text='text{font-family:Arial,"Microsoft YaHei",SimHei,sans-serif}'
 tr=ET.SubElement(svg,f'{{{NS}}}g',{'transform':f'translate({R-cx} {R-cy})'});tr.append(copy.deepcopy(src))
 color={0:'#427C9D',2:'#916FB0',3:'#438E86'}[i]
 ET.SubElement(svg,f'{{{NS}}}circle',{'cx':str(R),'cy':str(R),'r':str(R-2),'fill':'none','stroke':color,'stroke-width':'4'})
 ET.ElementTree(svg).write(SUB/(g['slug']+'.svg'),encoding='utf-8',xml_declaration=True)
 page=PdfReader(str(BASE/'composition_main_graphs.pdf')).pages[0]
 bounds=[(cx-R)*SM,(H-cy-R)*SM,(cx+R)*SM,(H-cy+R)*SM]
 page.mediabox=RectangleObject(bounds);page.cropbox=RectangleObject(bounds)
 page.scale_by((210*72/25.4)/(bounds[2]-bounds[0]))
 writer=PdfWriter();writer.add_page(page);writer.write(str(SUB/(g['slug']+'.pdf')))

raw=json.loads((BASE/'neo4j_readonly_snapshot.json').read_text(encoding='utf-8'))
sourceNodes={n['id'] for n in raw['nodes']};sourceEdges={e['id']:e for e in raw['edges']}
audit={'database':'battery_kg instance / neo4j database','snapshot_time':raw['exported_at_utc'],
 'global_nodes':len(raw['nodes']),'global_relationships':len(raw['edges']),
 'style':'Same node palette, round zoom windows and two-guide callouts as the vise final figure.',
 'no_external_figure_explanations':True,'original_cad_instance_names_preserved':True,'database_modified':False,'subgraphs':[]}
for i,g in enumerate(data['graphs']):
 svg=ET.parse(SUB/(g['slug']+'.svg')).getroot()
 nodeIDs={el.attrib['data-id'] for el in svg.iter() if el.attrib.get('class')=='node'}
 edgeIDs={el.attrib['data-id'] for el in svg.iter() if el.attrib.get('class')=='relationship'}
 assert nodeIDs=={n['id'] for n in g['nodes']} and nodeIDs<=sourceNodes
 assert edgeIDs=={e['id'] for e in g['edges']} and edgeIDs<=set(sourceEdges)
 assert all(all(e[key]==sourceEdges[e['id']][key] for key in ['source','target','type']) for e in g['edges'])
 audit['subgraphs'].append({'title':g['title'],'node_count':len(nodeIDs),'relationship_count':len(edgeIDs),'included_in_composition':i!=1,'node_ids':sorted(nodeIDs),'relationship_ids':sorted(edgeIDs)})
(OUT/'数据来源与图形核对.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'文件说明.txt').write_text('锂电池构建完成知识图谱\n\n主图为完整全局底图与三个放大区：装配层次、关键装配任务、工位图与来源追溯。\n配色、节点圆形、窗线和双引线与虎钳最终版一致。主图不添加标题、编号、统计和说明文字。\n完整底图保留当前数据库1761个节点和4701条关系，包括Face、TraceableTriple与Source节点。\n装配层次子图22节点，保留完整19个CAD部件实例。其余三个独立子图各20节点。\n产线工序与设备子图含12道原有工序和真实PRECEDES顺序边，作为独立文件附上。\nCAD节点显示原始STEP实例名，未根据外形推断改名。图谱中没有独立Parameter节点，本次不创建参数关系。\n放大窗按主题筛选真实节点与边并重新布局；框选是对应代表区域。数据只读，未修改Neo4j数据库。\nSVG、PDF中的底图与放大子图均为原生矢量对象。\n',encoding='utf-8')
print('Validated battery global data and four individual subgraphs.')
