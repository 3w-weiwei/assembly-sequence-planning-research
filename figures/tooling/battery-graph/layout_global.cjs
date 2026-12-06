const fs=require('fs'),path=require('path'),vm=require('vm');
const base=__dirname,box={exports:{},module:{exports:{}},setTimeout,clearTimeout,setInterval,clearInterval,performance};
vm.createContext(box);vm.runInContext(fs.readFileSync(path.join(base,'d3.v7.min.js'),'utf8'),box);
const d3=box.exports,data=JSON.parse(fs.readFileSync(path.join(base,'normalized_snapshot.json'),'utf8'));
const nodes=data.nodes.map(n=>({...n})),by=new Map(nodes.map(n=>[n.id,n]));
const links=data.edges.map(e=>({...e}));
const aux=n=>['Face','TraceableTriple'].includes(n.labels[0]);
const core=nodes.filter(n=>!aux(n)),coreIds=new Set(core.map(n=>n.id));
function goal(n){
 const l=n.labels[0],p=n.props;
 if(['Part','Product','Assembly','StepComponent','StepFile','Face'].includes(l))return [-600,260];
 if(l==='Source'){
  if(p.source_artifact==='step')return [-500,100];
  if(p.source_type==='image')return [620,480];
  return [450,-520];
 }
 if(l==='TraceableTriple')return p.source_artifact==='step'?[-550,230]:[600,-180];
 if(l==='Doc')return [320,-500];
 return [600,-240];
}
for(const n of nodes){[n.gx,n.gy]=goal(n);}
const coreLinks=links.filter(e=>coreIds.has(e.source)&&coreIds.has(e.target)&&e.source!==e.target).map(e=>({...e}));
const sim0=d3.forceSimulation(core).randomSource(d3.randomLcg(.715)).stop()
 .force('link',d3.forceLink(coreLinks).id(n=>n.id).distance(100).strength(.1))
 .force('charge',d3.forceManyBody().strength(-340))
 .force('collide',d3.forceCollide(24).iterations(2))
 .force('x',d3.forceX(n=>n.gx).strength(.008)).force('y',d3.forceY(n=>n.gy).strength(.008))
 .alphaDecay(.014);
sim0.tick(500);
const leaves=new Map();
for(const e of links)if(e.type==='HAS_FACE'){
 if(!leaves.has(e.source))leaves.set(e.source,[]);leaves.get(e.source).push(by.get(e.target));
}
for(const [id,ns] of leaves){const parent=by.get(id);ns.forEach((n,i)=>{const a=i*Math.PI*(3-Math.sqrt(5)),r=10*Math.sqrt(i+.5);n.x=parent.x+r*Math.cos(a);n.y=parent.y+r*Math.sin(a);n.vx=n.vy=0;});}
const heads=new Map(),tails=new Map();
for(const e of links){if(e.type==='TRIPLE_HEAD')heads.set(e.target,e.source);if(e.type==='TRIPLE_TAIL')tails.set(e.source,e.target);}
for(const n of nodes)if(n.labels[0]==='TraceableTriple'){
 const a=by.get(heads.get(n.id)),b=by.get(tails.get(n.id));
 n.x=a&&b?(a.x+b.x)/2:n.gx;n.y=a&&b?(a.y+b.y)/2:n.gy;
 n.x+=((parseInt(n.id.split(':').at(-1))%7)-3)*5;n.y+=((parseInt(n.id.split(':').at(-1))%11)-5)*4;n.vx=n.vy=0;
}
function r(n){const l=n.labels[0];if(l==='Face')return 3.4;if(l==='TraceableTriple')return 3.5;if(l==='Source')return 8;if(['Product','Assembly','Doc'].includes(l))return 24;return 18;}
const sim=d3.forceSimulation(nodes).randomSource(d3.randomLcg(.715)).stop()
 .force('link',d3.forceLink(links).id(n=>n.id).distance(e=>['TRIPLE_HEAD','TRIPLE_TAIL'].includes(e.type)?26:(e.type==='HAS_FACE'?50:(e.type==='FROM_SOURCE'?70:115))).strength(e=>['TRIPLE_HEAD','TRIPLE_TAIL'].includes(e.type)?.16:(e.type==='FROM_SOURCE'?.025:.13)))
 .force('charge',d3.forceManyBody().strength(n=>aux(n)?-7.5:(n.labels[0]==='Source'?-70:-215)).theta(.85))
 .force('collide',d3.forceCollide(n=>r(n)+2).iterations(2))
 .force('x',d3.forceX(n=>n.gx).strength(n=>n.labels[0]==='Source'?.012:.0038)).force('y',d3.forceY(n=>n.gy).strength(n=>n.labels[0]==='Source'?.012:.0038))
 .velocityDecay(.36).alphaDecay(.008);
for(let i=0;i<1100;i++){sim.tick();if(i%275===0)console.log('Global layout:',i,'ticks');}
const minX=d3.min(nodes,n=>n.x-r(n)),minY=d3.min(nodes,n=>n.y-r(n)),maxX=d3.max(nodes,n=>n.x+r(n)),maxY=d3.max(nodes,n=>n.y+r(n));
for(const n of nodes){n.x-=minX-75;n.y-=minY-75;n.radius=r(n);delete n.index;delete n.vx;delete n.vy;delete n.gx;delete n.gy;}
const result={...data,nodes,edges:data.edges,width:maxX-minX+150,height:maxY-minY+150,layout:{engine:'D3.js v7.9.0',allNodes:true,allRelationships:true}};
fs.writeFileSync(path.join(base,'global_layout.json'),JSON.stringify(result));
console.log(JSON.stringify({nodes:nodes.length,edges:data.edges.length,width:result.width,height:result.height}));
