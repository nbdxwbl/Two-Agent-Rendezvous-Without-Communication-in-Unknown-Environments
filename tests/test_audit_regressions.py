from types import SimpleNamespace
from algorithms.cut_short_dfs import CutShortDFS
from simulation.records import CellState, Action

def test_evacuation_updates_heading():
    p=CutShortDFS()
    p._update_pruning=lambda observation: False
    p._evacuation_path=[(0,0),(1,0)]
    p._evacuation_target=(1,0)
    o=SimpleNamespace(position=(0,0),known_state=lambda cell: CellState.FREE)
    assert p.select_action(o)==Action.RIGHT
    assert p._heading==Action.RIGHT

def test_evacuation_excludes_old_pruning():
    p=CutShortDFS()
    p._pruned_cells={(1,0)}
    o=SimpleNamespace(position=(0,0),known_free_cells=((0,0),(1,0),(2,0),(3,0)))
    captured={}
    def path(free,start,goals):
        captured['free']=free
        return None
    p._shortest_path=path
    p._prepare_evacuation(o,{(2,0)})
    assert (1,0) not in captured['free']
