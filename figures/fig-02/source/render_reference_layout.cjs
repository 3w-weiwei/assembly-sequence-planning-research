const fs=require('fs'),path=require('path');
const sharp=require('C:/Users/vv339/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/sharp');
(async()=>{
 const name='装配知识图谱_参考式三面展开',svg=fs.readFileSync(path.join(__dirname,name+'.svg'));
 for(const scale of [1,2]){
  await sharp(svg,{density:72*scale}).withMetadata({density:300}).png().toFile(path.join(__dirname,name+(scale===1?'_预览.png':'_高清.png')));
 }
 console.log('Reference-style PNGs exported.');
})().catch(e=>{console.error(e);process.exit(1)});
