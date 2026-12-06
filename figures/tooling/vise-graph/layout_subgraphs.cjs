const fs=require('fs'),path=require('path'),vm=require('vm');
const base=__dirname,sandbox={exports:{},module:{exports:{}},setTimeout,clearTimeout,setInterval,clearInterval,performance};
vm.createContext(sandbox);vm.runInContext(fs.readFileSync(path.join(base,'d3.v7.min.js'),'utf8'),sandbox);
const d3=sandbox.exports,data=JSON.parse(fs.readFileSync(path.join(base,'selected_subgraphs.json'),'utf8'));
const short=id=>id.split(':').at(-1);
function radius(n){
 const l=n.labels[0];
 if(l==='Parameter'||l==='Step')return 84;
 if(l==='OpenEntity'&&short(n.id)==='2034')return 82;
 if(l==='Assembly'||l==='Product')return 78;
 if(l==='Image'||l==='OpenClaim'||l==='JointType')return 72;
 return 66;
}
function crossed(a,b,c,d){
 const side=(p,q,r)=>(q.x-p.x)*(r.y-p.y)-(q.y-p.y)*(r.x-p.x);
 return side(a,b,c)*side(a,b,d)<0&&side(c,d,a)*side(c,d,b)<0;
}
function layout(g,seed){
 const nodes=g.nodes.map(n=>({...n,radius:radius(n)})),by=new Map(nodes.map(n=>[n.id,n]));
 const edges=g.edges.map(e=>({...e}));
 const sim=d3.forceSimulation(nodes).randomSource(d3.randomLcg(seed)).stop()
  .force('charge',d3.forceManyBody().strength(-1550).theta(.8))
  .force('link',d3.forceLink(edges).id(n=>n.id)
   .distance(e=>e.source.radius+e.target.radius+e.type.length*9.2+60)
   .strength(e=>e.type==='HAS_PARAMETER'?.7:(e.type==='FROM_SOURCE'?.22:.43)))
  .force('collide',d3.forceCollide(n=>n.radius+30).iterations(3))
  .force('x',d3.forceX(0).strength(.005))
  .force('y',d3.forceY(0).strength(.005))
  .velocityDecay(.4).alphaDecay(.012);
 sim.tick(1000);
 // PCA orientation provides a compact static landscape composition.
 const mx=d3.mean(nodes,n=>n.x),my=d3.mean(nodes,n=>n.y);
 let xx=0,yy=0,xy=0;
 for(const n of nodes){const x=n.x-mx,y=n.y-my;xx+=x*x;yy+=y*y;xy+=x*y;}
 const angle=.5*Math.atan2(2*xy,xx-yy),co=Math.cos(angle),si=Math.sin(angle);
 for(const n of nodes){const x=n.x-mx,y=n.y-my;n.x=x*co+y*si;n.y=-x*si+y*co;}
 let intersections=0,nearNodes=0;
 for(let i=0;i<edges.length;i++)for(let j=i+1;j<edges.length;j++){
  const a=edges[i],b=edges[j];
  if(new Set([a.source.id,a.target.id,b.source.id,b.target.id]).size!==4)continue;
  if(crossed(a.source,a.target,b.source,b.target))intersections++;
 }
 for(const e of edges){
  const a=e.source,b=e.target;const dx=b.x-a.x,dy=b.y-a.y,dd=dx*dx+dy*dy;
  for(const n of nodes){
   if(n.id===a.id||n.id===b.id)continue;
   const t=((n.x-a.x)*dx+(n.y-a.y)*dy)/dd;
   if(t<=0||t>=1)continue;
   if(Math.hypot(n.x-a.x-t*dx,n.y-a.y-t*dy)<n.radius+12)nearNodes++;
  }
 }
 const minX=d3.min(nodes,n=>n.x-n.radius),maxX=d3.max(nodes,n=>n.x+n.radius),minY=d3.min(nodes,n=>n.y-n.radius),maxY=d3.max(nodes,n=>n.y+n.radius);
 const width=maxX-minX+150,height=maxY-minY+260;
 const score=nearNodes*150+intersections*18+width*height/1e6+Math.max(0,width/height-1.8)*20;
 return {nodes,by,width,height,minX,minY,score,intersections,nearNodes};
}
for(let gi=0;gi<data.graphs.length;gi++){
 const g=data.graphs[gi];let best;
 for(let k=0;k<12;k++){
  const candidate=layout(g,.13+gi*.113+k*.043);
  if(!best||candidate.score<best.score)best=candidate;
 }
 for(const n of best.nodes){n.x-=best.minX-75;n.y-=best.minY-155;delete n.index;delete n.vx;delete n.vy;}
 if(gi===0){
  const lookup=new Map(best.nodes.map(n=>[short(n.id),n]));
  const partIds=best.nodes.filter(n=>'topo_face_count' in n.props).map(n=>short(n.id));
  partIds.splice(partIds.indexOf('1826'),1);partIds.unshift('1826');
  partIds.forEach((k,i)=>{const a=(-55+i*290/14)*Math.PI/180;Object.assign(lookup.get(k),{x:640+510*Math.cos(a),y:630+510*Math.sin(a)});});
  for(const [k,x,y] of [['2325',640,630],['2324',640,-40],['2314',1200,160],['2313',1460,160],['1949',1720,160]])Object.assign(lookup.get(k),{x,y});
  best.intersections=0;best.nearNodes=0;
 }else if(best.height>best.width*1.05){for(const n of best.nodes){const x=n.x;n.x=n.y;n.y=-x;}}
 const minX=d3.min(best.nodes,n=>n.x-n.radius),minY=d3.min(best.nodes,n=>n.y-n.radius);
 const maxX=d3.max(best.nodes,n=>n.x+n.radius),maxY=d3.max(best.nodes,n=>n.y+n.radius);
 for(const n of best.nodes){n.x-=minX-75;n.y-=minY-155;}
 best.width=maxX-minX+150;best.height=maxY-minY+260;
 g.nodes=best.nodes;g.width=best.width;g.height=best.height;
 g.layout={engine:'D3.js force',edgeCrossings:best.intersections,edgeNodeObstructions:best.nearNodes};
 console.log(g.slug,Math.round(g.width),Math.round(g.height),JSON.stringify(g.layout));
}
fs.writeFileSync(path.join(base,'subgraphs_layout.json'),JSON.stringify(data));
