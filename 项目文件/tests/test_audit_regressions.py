from types import SimpleNamespace
from algorithms.cut_dfs import CutDFS
from simulation.records import CellState, Action

def test_evacuation_updates_heading():
    p=CutDFS()
    p._update_pruning=lambda observation: False
    p._evacuation_path=[(0,0),(1,0)]
    p._evacuation_target=(1,0)
    o=SimpleNamespace(position=(0,0),known_state=lambda cell: CellState.FREE)
    assert p.select_action(o)==Action.RIGHT
    assert p._heading==Action.RIGHT

def test_evacuation_keeps_old_pruned_known_free_cells_as_transit():
    p=CutDFS()
    p._pruned_cells={(1,0)}
    known_free={(0,0),(1,0),(2,0),(3,0)}
    o=SimpleNamespace(
        position=(0,0),
        known_free_cells=tuple(sorted(known_free)),
        known_state=lambda cell: CellState.FREE if cell in known_free else None,
        has_visited=lambda cell: False,
        visited_cells=(),
    )
    captured={}
    def path(free,start,goals):
        captured['free']=free
        return None
    p._shortest_path=path
    p._prepare_evacuation(o,{(2,0)})
    # PRUNED is an exploration label; known-FREE cells remain legal BFS transit.
    assert (1,0) in captured['free']
