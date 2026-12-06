const fs=require('fs'),path=require('path');
const sharp=require('C:/Users/vv339/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/sharp');
const {createCanvas,loadImage}=require('C:/Users/vv339/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@napi-rs/canvas');
(async()=>{
 const name='装配知识图谱_长方体样机',g=JSON.parse(fs.readFileSync(path.join(__dirname,'cuboid_geometry.json'),'utf8'));
 const assets={};for(const face of g.faces){
  assets[face.key]=await loadImage(await sharp(fs.readFileSync(face.file)).png().toBuffer());
 }
 function polygon(c,points){c.beginPath();points.forEach((p,i)=>i?c.lineTo(...p):c.moveTo(...p));c.closePath()}
 for(const factor of [1,2]){
  const canvas=createCanvas(g.width*factor,g.height*factor),c=canvas.getContext('2d');
  c.scale(factor,factor);c.fillStyle='white';c.fillRect(0,0,g.width,g.height);
  c.save();c.filter='blur(35px)';c.globalAlpha=.13;c.fillStyle='#26313c';c.beginPath();c.ellipse(1700,g.bottom+80,1120,85,0,0,2*Math.PI);c.fill();c.restore();
  for(const face of g.faces){
   polygon(c,face.corners);c.fillStyle='white';c.fill();
   for(const tri of face.triangles){c.save();polygon(c,tri.clip);c.clip();c.transform(...tri.matrix);c.drawImage(assets[face.key],0,0);c.restore()}
   polygon(c,face.corners);c.strokeStyle='#a9b2ba';c.lineWidth=3;c.lineJoin='round';c.stroke();
  }
  const output=path.join(__dirname,name+(factor===1?'_预览.png':'_高清.png'));
  await sharp(canvas.toBuffer('image/png')).withMetadata({density:300}).png().toFile(output);
  console.log('Rendered '+factor+'x cuboid.');
 }
 console.log('Cuboid PNG outputs rendered.');
})().catch(e=>{console.error(e);process.exit(1)});
