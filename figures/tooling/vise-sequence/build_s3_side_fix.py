from pathlib import Path

script=Path(__file__).with_name('build_result_semantics.py').read_text(encoding='utf-8')
script=script.replace("'规划结果展示版_v4'","'S3装入侧修正版_v5'")
script=script.replace("'机用虎钳候选装配结果_轻量语义版'","'机用虎钳候选装配结果_S3修正版'")
script=script.replace("RECOLORED=OUT/'虎钳装配状态_蓝灰高亮.png'","RECOLORED=ROOT/'虎钳装配序列图_表7'/'规划结果展示版_v4'/'虎钳装配状态_蓝灰高亮.png'")

extension='''
S3_IMAGE=OUT/'S3_钳口板侧紧固.png'
s3_reader=ImageReader(str(S3_IMAGE));s3_w,s3_h=s3_reader.getSize()
d.svg.append('<defs><image id="s3_corrected" width="'+str(s3_w)+'" height="'+str(s3_h)+'" href="data:image/png;base64,'+base64.b64encode(S3_IMAGE.read_bytes()).decode()+'"/></defs>')
previous_asset=Diagram.asset
def fixed_side_asset(self,idx,x,y,w,h):
 if idx!=3:
  previous_asset(self,idx,x,y,w,h)
  return
 # Viewport crop focuses on the correctly fastened plate without repainting
 # the generated raster or changing the established step-node rectangle.
 x0,y0,x1,y1=s3_w*0.16,s3_h*0.015,s3_w*0.72,s3_h*0.73
 bw,bh=x1-x0,y1-y0;sc=min(w/bw,h/bh)
 ww,hh=bw*sc,bh*sc;xx=x+(w-ww)/2;yy=y+(h-hh)/2
 self.c.saveState();p=self.c.beginPath();p.rect(xx,H-yy-hh,ww,hh);self.c.clipPath(p,stroke=0,fill=0)
 self.c.drawImage(s3_reader,xx-x0*sc,H-yy-(s3_h-y0)*sc,s3_w*sc,s3_h*sc)
 self.c.restoreState()
 self.svg.append(f'<svg x="{xx}" y="{yy}" width="{ww}" height="{hh}" viewBox="{x0} {y0} {bw} {bh}" overflow="hidden"><use href="#s3_corrected"/></svg>')
Diagram.asset=fixed_side_asset
'''
script=script.replace("Diagram.asset=semantic_asset", "Diagram.asset=semantic_asset\n"+extension)
exec(compile(script,str(Path(__file__)), 'exec'),globals())

data=json.loads((OUT/'步骤语义与标签.json').read_text(encoding='utf-8'))
data['S3_correction']='两枚紧固螺钉从已安装钳口板外侧穿过板孔进入固定钳座；局部相机改为板面正侧视。'
data['unchanged']='其余12个步骤图像、全部文字标签、图例和关系曲线与v4相同。'
(OUT/'步骤语义与标签.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
