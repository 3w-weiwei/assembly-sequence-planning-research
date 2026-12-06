from pathlib import Path
import json,xml.etree.ElementTree as ET
base=Path(__file__).resolve().parent;root=base.parent
data=json.loads((base/'selected_subgraphs.json').read_text(encoding='utf-8'))
styles=base/'styles';styles.mkdir(exist_ok=True)
palette={'Part':('#54CEBE','#34A99C'),'Product':('#FDA76D','#D58346'),'Assembly':('#FDA76D','#D58346'),'Doc':('#F99595','#CF7272'),'Step':('#F2D15C','#C4A943'),'Action':('#E5A1C8','#BE7BA4'),'Equipment':('#9AC8E8','#74A1C1'),'Image':('#CDAEF1','#A78ACB'),'Source':('#A8B9CF','#8196AE'),'TraceableTriple':('#E7AFBE','#C993A5')}
NS='http://www.w3.org/2000/svg';ET.register_namespace('',NS)
for graph in data['graphs']:
 svg=ET.Element(f'{{{NS}}}svg')
 for n in graph['nodes']:
  node=ET.SubElement(svg,f'{{{NS}}}g',{'class':'node','data-id':n['id']});fill,stroke=palette[n['labels'][0]]
  ET.SubElement(node,f'{{{NS}}}circle',{'fill':fill,'stroke':stroke})
  alias=data['aliases'][n['id']]
  for line in alias['lines']+[alias['role']]:ET.SubElement(node,f'{{{NS}}}text').text=line
 ET.ElementTree(svg).write(styles/(graph['slug']+'.svg'),encoding='utf-8')

old=(root/'.codex-kg-layout/compose_reflowed_zooms.py').read_text(encoding='utf-8')
start=old.index('def radius(n):')
p="from pathlib import Path\nimport json,math,re,copy\nimport xml.etree.ElementTree as ET\nfrom reportlab.pdfgen import canvas\nfrom pypdf import PdfReader,PdfWriter\nexec(Path(__file__).with_name('composition_base.py').read_text(encoding='utf-8'))\nOLD=TMP/'styles'\nshort=lambda node:node['id'].split(':')[-1]\npositions=json.loads((TMP/'circular_positions.json').read_text(encoding='utf-8'))\nif MODE=='main':positions=[{k:[v[0]*1.04,v[1]*1.04] for k,v in obj.items()} for obj in positions]\n"+old[start:]
end=p.index("overlay=TMP/")
p=p[:p.index('def radius(n):')]+'''def radius(n):
 label=n['labels'][0]
 if label in ['Product','Assembly']:return 62
 if label=='Step':return 57
 if label=='TraceableTriple':return 48
 if label=='Source':return 50
 if label=='Action':return 48
 if label=='Image':return 52
 if label=='Doc':return 60
 if label=='Part':return 50
 return 50

'''+p[end:]
p=p.replace("overlay=TMP/'zoom_composition_reflowed_graphs.pdf'","overlay=TMP/('composition_'+MODE+'_graphs.pdf')")
p=p.replace("'虎钳知识图谱_全局与四处局部放大.pdf'","(FILE_STEM+'.pdf')").replace("'虎钳知识图谱_全局与四处局部放大.svg'","(FILE_STEM+'.svg')")
p=p.replace("assert sum(el.attrib.get('class')=='node' for el in group.iter())==20","graph=next(g for g in data['graphs'] if g['slug']==group.attrib['data-subgraph'])\n  assert sum(el.attrib.get('class')=='node' for el in group.iter())==len(graph['nodes'])")
p=p.replace("'nodes':20","'nodes':len(g['nodes'])")
p=p.replace("print('Reflowed all four 20-node subgraphs into their circular windows.')","print('Rendered battery views:',[(a['title'],a['nodes'],a['relationships']) for a in audits])")
(base/'compose_battery.py').write_text(p,encoding='utf-8')
