const fs = require('fs');
const path = require('path');
const deps = 'C:/Users/vv339/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules';
const sharp = require(path.join(deps, 'sharp'));
const name = '装配知识图谱_三面空间布局';
(async () => {
 const svg = fs.readFileSync(path.join(__dirname, name+'.svg'));
 await sharp(svg, {density:72}).png().toFile(path.join(__dirname, name+'_预览.png'));
 await sharp(svg, {density:144}).png().toFile(path.join(__dirname, name+'_高清.png'));
 console.log('Rendered preview and high-resolution PNG.');
})().catch(err => { console.error(err); process.exit(1); });
