"""Verify a project checkout: python tools/performance_check.py ROOT OUTPUT [--profile|--random].

Compare trace digests between old/new checkouts. Timings exclude map loading
and digest generation, include Simulator construction/run, and do not export
plots or experiment files. --random runs 150 seeded behavior checks.
"""
import sys
if "--random" in sys.argv:
    import sys,json,hashlib
    from pathlib import Path
    sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
    import numpy as np
    from algorithms.edge import Edge
    from algorithms.explore_edge import ExploreEdge
    from algorithms.cut_dfs import CutDFS
    from algorithms.dfs import DepthFirstExplorationPolicy
    from algorithms.bfs import BreadthFirstExplorationPolicy
    from maps.grid_map import GridMap
    from simulation.simulator import Simulator
    out=[]
    for cls in (Edge,ExploreEdge,CutDFS,DepthFirstExplorationPolicy,BreadthFirstExplorationPolicy):
     for seed in range(30):
      rng=np.random.default_rng(seed)
      g=(rng.random((12,12))<.23).astype(int);g[0,:]=g[-1,:]=1;g[:,0]=g[:,-1]=1
      m=GridMap(g);cells=sorted(max(m.connected_components(4),key=len))
      a,b=cls(handedness='left'),cls(handedness='right',initial_heading='down')
      sim=Simulator(m,cells[0],cells[-1],a,b,max_steps=1000,algorithm_seed=seed)
      summary=sim.run()
      payload=[[r.to_dict() for r in sim.step_records],a.get_config(),b.get_config(),summary.agent_a,summary.agent_b]
      out.append([cls.__name__,seed,summary.steps,summary.status.value,hashlib.sha256(json.dumps(payload,sort_keys=True,default=str).encode()).hexdigest()])
    Path(sys.argv[2]).write_text(json.dumps(out,indent=2))
    print(len(out),'cases')
else:
    import sys,time,json,hashlib,cProfile,pstats
    from pathlib import Path
    sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
    from algorithms.edge import Edge
    from algorithms.explore_edge import ExploreEdge
    from algorithms.cut_dfs import CutDFS
    from algorithms.dfs import DepthFirstExplorationPolicy
    from algorithms.bfs import BreadthFirstExplorationPolicy
    from maps.map_loader import load_movingai_map
    from simulation.simulator import Simulator
    root=Path(sys.argv[1])
    rows=[]
    def run():
     for cls in (ExploreEdge,Edge,CutDFS,DepthFirstExplorationPolicy,BreadthFirstExplorationPolicy):
      for mapname,starta,startb in [('rooms/rooms_16_48.map',(10,22),(24,37)),('random/random_low_32.map',(18,2),(27,19))]:
       m=load_movingai_map(root/'maps/benchmarks/movingai'/mapname)
       pa=cls(handedness='right',initial_heading='up');pb=cls(handedness='left',initial_heading='down')
       t=time.perf_counter()
       sim=Simulator(m,starta,startb,pa,pb,max_steps=4072,algorithm_seed=2031)
       summary=sim.run()
       seconds=time.perf_counter()-t
       trace=[r.to_dict() for r in sim.step_records] + [pa.get_config(), pb.get_config()]
       rows.append(dict(algorithm=cls.__name__,map=mapname,seconds=seconds,steps=summary.steps,status=summary.status.value,trace=hashlib.sha256(json.dumps(trace,sort_keys=True,default=str).encode()).hexdigest()))
    if '--profile' in sys.argv:
     p=cProfile.Profile();p.runcall(run);pstats.Stats(p).strip_dirs().sort_stats('cumtime').print_stats(22)
    else:run()
    Path(sys.argv[2]).write_text(json.dumps(rows,indent=2))
    print(json.dumps(rows,indent=2))
