from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageFont
root=Path(__file__).resolve().parent.parent
paths=list((root/'案例原始资料/01虎钳-设计资料/机用虎钳整套图纸').glob('*.png'))
paths+=list((root/'案例原始资料/02锂电池-产线组装资料/作业指导书').glob('step*.png'))
paths+=list((root/'.codex-case-layout').glob('*doc*.png'))
font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',20)
w,h=1600,((len(paths)+3)//4)*300
sheet=Image.new('RGB',(w,h),'#e6e9ed'); d=ImageDraw.Draw(sheet)
for i,p in enumerate(paths):
 im=Image.open(p).convert('RGB'); im.thumbnail((380,255))
 x=(i%4)*400+10;y=(i//4)*300+30
 sheet.paste(im,(x+(380-im.width)//2,y))
 d.text((x,y-25),p.name,font=font,fill='black')
 print(p.name,Image.open(p).size)
sheet.save(root/'.codex-case-layout/source_contact.png')
