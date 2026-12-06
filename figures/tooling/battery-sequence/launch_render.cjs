const {spawnSync}=require('child_process');const path=require('path');
const env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
const r=spawnSync('D:/0Learn/myself/paper/code/only_viewer/node_modules/electron/dist/electron.exe',[path.join(__dirname,'render_electron.cjs')],{env,windowsHide:true,encoding:'utf8',timeout:90000});
process.stdout.write(r.stdout||'');process.stderr.write(r.stderr||'');
if(r.error)throw r.error;process.exit(r.status??1);
