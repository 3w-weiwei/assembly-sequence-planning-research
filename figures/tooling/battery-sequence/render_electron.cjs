const {app,BrowserWindow}=require('electron');
const fs=require('fs');const path=require('path');
app.commandLine.appendSwitch('use-angle','swiftshader');
app.commandLine.appendSwitch('enable-unsafe-swiftshader');
app.commandLine.appendSwitch('disable-gpu-sandbox');
app.whenReady().then(async()=>{
 const win=new BrowserWindow({show:false,width:1800,height:1200,webPreferences:{nodeIntegration:true,contextIsolation:false,webSecurity:false,backgroundThrottling:false}});
 win.webContents.on('console-message',(_e,level,msg)=>{if(level>=2)process.stderr.write(msg+'\n');});
 try{
  await win.loadFile(path.join(__dirname,'cad_renderer.html'));
  await win.webContents.executeJavaScript(`new Promise((resolve,reject)=>{let n=0;const t=setInterval(()=>{if(window.assetRendererReady){clearInterval(t);resolve(true)}else if(++n>200){clearInterval(t);reject(new Error('renderer did not initialize'))}},50)})`);
  const out=path.resolve(__dirname,'../锂电池装配序列图_表9/CAD阶段素材');fs.mkdirSync(out,{recursive:true});
  const metadata=[];
  for(const ghost of [false,true])for(let i=1;i<=6;i++){
   const r=await win.webContents.executeJavaScript(`window.renderStage(${i},${ghost})`);
   const name=`${r.step}_${ghost?'透明上下文':'完成位姿'}.png`;
   fs.writeFileSync(path.join(out,name),Buffer.from(r.png.split(',')[1],'base64'));
   delete r.png;r.filename=name;metadata.push(r);process.stdout.write(name+'\n');
  }
  fs.writeFileSync(path.resolve(__dirname,'render_metadata.json'),JSON.stringify(metadata,null,2));
  win.destroy();app.exit(0);
 }catch(e){process.stderr.write(String(e.stack||e));app.exit(1);}
});
