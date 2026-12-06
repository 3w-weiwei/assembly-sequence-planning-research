from pathlib import Path
base=Path(__file__).resolve().parent
root=base.parent
p=(root/'.codex-kg-layout/render_full_d3.py').read_text(encoding='utf-8')
p=p.replace('案例插图_虎钳知识图谱','案例插图_锂电池知识图谱').replace('.codex-kg-layout/full_d3_layout.json','.codex-battery-kg-layout/global_layout.json').replace('虎钳知识图谱','锂电池知识图谱')
p=p.replace('def txt(x,y,text',"palette.update({'TraceableTriple':('#E7AFBE','#C993A5'),'Source':('#A8B9CF','#8196AE')})\ndef txt(x,y,text")
p=p.replace("face=e['type']=='HAS_FACE'","face=(e['type'] in ['HAS_FACE','TRIPLE_HEAD','TRIPLE_TAIL'] or ns[e['source']]['labels'][0] in ['TraceableTriple','Face'] or ns[e['target']]['labels'][0] in ['TraceableTriple','Face'])")
a=p.index('def caption(n):');b=p.index('for n in nodes:',a)
p=p[:a]+"aliases=json.loads((ROOT/'.codex-battery-kg-layout/selected_subgraphs.json').read_text(encoding='utf-8'))['aliases']\ndef caption(n):\n if n['labels'][0] in ['Face','TraceableTriple','Source']:return []\n return aliases[n['id']]['lines'][:3]\n\n"+p[b:]
p=p.replace("sum(1 for count in data['layout']['components'] if count==1)","sum(1 for n in nodes if not any(e['source']==n['id'] or e['target']==n['id'] for e in edges))")
p=p[:p.index("(OUT/'说明.txt')")]+"print('Rendered full battery graph:',len(nodes),'nodes,',len(edges),'relationships')\n"
(base/'render_global.py').write_text(p,encoding='utf-8')
