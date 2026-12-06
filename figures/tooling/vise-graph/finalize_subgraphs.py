from pathlib import Path
from PIL import Image
from pypdf import PdfReader,PdfWriter
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'案例插图_虎钳知识图谱/关键子图'
names=['01_装配层次与实例映射','02_关键参数与图纸来源','03_装配要求动作与工具','04_连接类型与跨模态追溯']
CELL=1700
sheet=Image.new('RGB',(CELL*2,CELL*2),'white')
ET.register_namespace('','http://www.w3.org/2000/svg')
svg=ET.Element('{http://www.w3.org/2000/svg}svg',{'width':'320mm','height':'320mm','viewBox':f'0 0 {CELL*2} {CELL*2}'})
ET.SubElement(svg,'{http://www.w3.org/2000/svg}rect',{'width':str(CELL*2),'height':str(CELL*2),'fill':'white'})
writer=PdfWriter()
for i,name in enumerate(names):
 im=Image.open(OUT/(name+'_600dpi.png')).convert('RGB')
 print(name,im.size)
 im.thumbnail((CELL-30,CELL-30))
 x=(i%2)*CELL+(CELL-im.width)//2;y=(i//2)*CELL+10
 sheet.paste(im,(x,y))
 child=ET.fromstring((OUT/(name+'.svg')).read_text(encoding='utf-8'))
 child.attrib.update({'x':str((i%2)*CELL+15),'y':str((i//2)*CELL+10),'width':str(CELL-30),'height':str(CELL-30),'preserveAspectRatio':'xMidYMin meet'})
 for el in child.iter():
  if 'id' in el.attrib:el.attrib['id']=str(i)+'_'+el.attrib['id']
 svg.append(child)
 writer.append(str(OUT/(name+'.pdf')))
sheet.save(OUT/'虎钳关键子图_汇总.png')
preview=sheet.copy();preview.thumbnail((2400,2400));preview.save(OUT/'虎钳关键子图_预览.png')
ET.ElementTree(svg).write(OUT/'虎钳关键子图_汇总.svg',encoding='utf-8',xml_declaration=True)
writer.write(str(OUT/'虎钳关键子图_四页.pdf'))
