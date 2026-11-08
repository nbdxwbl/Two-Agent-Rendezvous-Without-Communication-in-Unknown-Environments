"""Reproduce the fixed 471-case comparison; overwrites results/chat_evaluation.csv."""
import csv,json,random,sys,time
from pathlib import Path

from algorithms.corner_pro import CornerPro
from algorithms.chat import Chat
from maps.map_loader import load_movingai_map
from simulation.simulator import Simulator
Path('results').mkdir(exist_ok=True)
rows=[]
large=sorted(p for p in Path('maps/benchmarks/movingai').rglob('*.map') if 'source_archive' not in str(p))
small=sorted(Path('maps/benchmarks/simple_test_maps/maps').rglob('*.map'))
for family,paths,seeds in [('small',small,10),('large',large,3)]:
 for p in paths:
  grid=load_movingai_map(p);cells=sorted(max(grid.connected_components(4),key=len))
  if len(cells)<2:continue
  limit=2*len(cells) if family=='small' else 1024
  for seed in range(2050,2050+seeds):
   a,b=random.Random(seed).sample(cells,2)
   for name,cls,kwargs in [('corner_pro',CornerPro,{}),('chat256',Chat,{'scout_steps':256}),('chat0',Chat,{'scout_steps':0})]:
    pa=cls(handedness='right',initial_heading='up',**kwargs);pb=cls(handedness='left',initial_heading='down',**kwargs)
    s=Simulator(grid,a,b,pa,pb,max_steps=limit,retain_history=False).run()
    rows.append(dict(family=family,map=p.stem,seed=seed,start_a=str(a),start_b=str(b),algorithm=name,limit=limit,success=s.success,steps=s.steps,moves=s.agent_a['move_count']+s.agent_b['move_count'],seconds=s.elapsed_seconds))
  print(family,p.stem,len(rows),flush=True)
  with open('results/chat_evaluation.csv','w') as f:
   w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('DONE',len(rows))
