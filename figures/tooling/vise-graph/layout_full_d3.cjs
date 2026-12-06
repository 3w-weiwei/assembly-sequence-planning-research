const fs=require('fs');
const path=require('path');
const vm=require('vm');
const root=__dirname;
const sandbox={exports:{},module:{exports:{}},setTimeout,clearTimeout,setInterval,clearInterval,performance};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root,'d3.v7.min.js'),'utf8'),sandbox);
const d3=sandbox.exports;
const data=JSON.parse(fs.readFileSync(path.join(root,'neo4j_readonly_snapshot.json'),'utf8'));
const nodes=data.nodes.map(n=>({id:n.id,labels:n.labels,props:n.props}));
const byId=new Map(nodes.map(n=>[n.id,n]));
const edges=data.edges.map(e=>({...e}));
const adj=new Map(nodes.map(n=>[n.id,[]]));
for(const e of edges){adj.get(e.source).push(e.target);adj.get(e.target).push(e.source);}
const seen=new Set(),components=[];
for(const n of nodes){
 if(seen.has(n.id))continue;
 const queue=[n.id],comp=[];seen.add(n.id);
 for(let i=0;i<queue.length;i++){
  const id=queue[i];comp.push(byId.get(id));
  for(const j of adj.get(id))if(!seen.has(j)){seen.add(j);queue.push(j);}
 }
 components.push(comp);
}
components.sort((a,b)=>b.length-a.length);
const groups=components.filter(c=>c.length>1);
const isolated=components.filter(c=>c.length===1).flat();
function layout(group,geometric,seed){
 const ids=new Set(group.map(n=>n.id));
 const links=edges.filter(e=>ids.has(e.source)&&ids.has(e.target)&&e.source!==e.target).map(e=>({...e}));
 const core=group.filter(n=>!n.labels.includes('Face'));
 const coreIds=new Set(core.map(n=>n.id));
 const coreLinks=links.filter(e=>coreIds.has(e.source)&&coreIds.has(e.target)).map(e=>({...e}));
 const coreSim=d3.forceSimulation(core).randomSource(d3.randomLcg(seed)).stop()
  .force('link',d3.forceLink(coreLinks).id(n=>n.id).distance(86).strength(.11))
  .force('charge',d3.forceManyBody().strength(-260).theta(.85))
  .force('collide',d3.forceCollide(28).iterations(2))
  .force('x',d3.forceX(0).strength(.007))
  .force('y',d3.forceY(0).strength(.007))
  .alphaDecay(.014).velocityDecay(.36);
 coreSim.tick(430);
 if(geometric){
  const leaves=new Map();
  for(const e of links)if(e.type==='HAS_FACE'){
   if(!leaves.has(e.source))leaves.set(e.source,[]);leaves.get(e.source).push(byId.get(e.target));
  }
  for(const [id,ns] of leaves){
   const parent=byId.get(id);
   ns.forEach((n,i)=>{const a=i*Math.PI*(3-Math.sqrt(5));const r=7.7*Math.sqrt(i+.5);n.x=parent.x*1.8+r*Math.cos(a);n.y=parent.y*1.8+r*Math.sin(a);n.vx=0;n.vy=0;});
  }
  for(const n of core){n.x*=1.8;n.y*=1.8;n.vx=0;n.vy=0;}
 }
 const sim=d3.forceSimulation(group).randomSource(d3.randomLcg(seed)).stop()
  .force('link',d3.forceLink(links).id(n=>n.id)
   .distance(e=>e.type==='HAS_FACE'?62:100)
   .strength(e=>e.type==='HAS_FACE'?.16:.12))
  .force('charge',d3.forceManyBody().strength(n=>n.labels.includes('Face')?-10:-190).theta(.85))
  .force('collide',d3.forceCollide(n=>n.labels.includes('Face')?5.1:28).iterations(2))
  .force('x',d3.forceX(0).strength(.0018))
  .force('y',d3.forceY(0).strength(.0018))
  .alphaDecay(.009).velocityDecay(.34);
 for(let i=0;i<1000;i++){sim.tick();if(i%250===0)console.log('Layout',group.length,'nodes:',i,'ticks');}
 // Rotate only the drawing coordinates, keeping all graph topology unchanged.
 const cx=d3.mean(group,n=>n.x),cy=d3.mean(group,n=>n.y);
 let xx=0,yy=0,xy=0;
 for(const n of group){const x=n.x-cx,y=n.y-cy;xx+=x*x;yy+=y*y;xy+=x*y;}
 const angle=.5*Math.atan2(2*xy,xx-yy),ca=Math.cos(angle),sa=Math.sin(angle);
 for(const n of group){const x=n.x-cx,y=n.y-cy;n.x=x*ca+y*sa;n.y=-x*sa+y*ca;}
 return bounds(group);
}
function radius(n){
 if(n.labels.includes('Face'))return 3.7;
 if(n.labels.some(l=>l.startsWith('Ontology')))return 14;
 if(n.labels.includes('Assembly')||n.labels.includes('Product'))return 32;
 if(n.labels.includes('Part'))return 26;
 return 24;
}
function bounds(ns){return {minX:d3.min(ns,n=>n.x-radius(n)),maxX:d3.max(ns,n=>n.x+radius(n)),minY:d3.min(ns,n=>n.y-radius(n)),maxY:d3.max(ns,n=>n.y+radius(n))};}
const main=groups[0];const mainBounds=layout(main,true,.371);
let nextY=mainBounds.minY+55;
for(let i=1;i<groups.length;i++){
 const g=groups[i],b=layout(g,false,.281+i*.03);
 const shiftX=mainBounds.maxX+140-b.minX,shiftY=nextY-b.minY;
 for(const n of g){n.x+=shiftX;n.y+=shiftY;}
 nextY=b.maxY+shiftY+100;
}
if(isolated.length){
 const sim=d3.forceSimulation(isolated).randomSource(d3.randomLcg(.123)).stop()
  .force('charge',d3.forceManyBody().strength(-95))
  .force('collide',d3.forceCollide(17).iterations(2))
  .force('x',d3.forceX(0).strength(.04)).force('y',d3.forceY(0).strength(.04));
 sim.tick(600);
 const b=bounds(isolated);const shiftX=mainBounds.maxX+140-b.minX,shiftY=nextY-b.minY;
 for(const n of isolated){n.x+=shiftX;n.y+=shiftY;}
}
const bbox=bounds(nodes),pad=65;
for(const n of nodes){n.x-=bbox.minX-pad;n.y-=bbox.minY-pad;n.radius=radius(n);delete n.vx;delete n.vy;delete n.index;}
const result={...data,nodes,edges,width:bbox.maxX-bbox.minX+pad*2,height:bbox.maxY-bbox.minY+pad*2,
 layout:{engine:'D3.js v7.9.0 d3-force',components:components.map(c=>c.length),allNodes:true,allRelationships:true,seed:.371}};
fs.writeFileSync(path.join(root,'full_d3_layout.json'),JSON.stringify(result));
console.log(JSON.stringify({nodes:nodes.length,edges:edges.length,width:result.width,height:result.height,components:result.layout.components.filter(n=>n>1),isolated:isolated.length}));
