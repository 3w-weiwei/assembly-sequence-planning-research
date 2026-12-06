const path=require('path'),fs=require('fs');
const deps='C:/Users/vv339/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules';
const sharp=require(path.join(deps,'sharp'));
const {loadImage,createCanvas}=require(path.join(deps,'@napi-rs/canvas'));
(async()=>{
const g=JSON.parse(fs.readFileSync(path.join(__dirname,'cuboid_geometry.json'),'utf8'));
for(const face of g.faces){
const normalized=await sharp(fs.readFileSync(face.file)).png().toBuffer();
const image=await loadImage(normalized);console.log(face.key,image.width,image.height);
}
})().catch(e=>{console.error(e);process.exit(1)});
