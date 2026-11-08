from types import SimpleNamespace
from algorithms.corner import Corner
from algorithms.cut_short_dfs import CutShortDFS
from algorithms.names import canonical_algorithm_name, algorithm_result_label
from simulation.records import Action, CellState

def obs(position):
    cells={(0,0),(1,0),(2,0),(0,1),(0,2),(1,2)}
    return SimpleNamespace(position=position,known_state=lambda p: CellState.FREE if p in cells else CellState.OBSTACLE)

def test_wait_triggers_shortest_reachable_corner_and_permanent_wait(monkeypatch):
    calls=[]
    def wait(self,o):
        calls.append(o.position)
        return Action.WAIT
    monkeypatch.setattr(CutShortDFS,'select_action',wait)
    p=Corner()
    assert p.select_action(obs((0,0)))==Action.DOWN
    assert p._corner_target==(1,2)
    assert p.select_action(obs((0,1)))==Action.DOWN
    assert p.select_action(obs((0,2)))==Action.RIGHT
    assert p.select_action(obs((1,2)))==Action.WAIT
    assert p.select_action(obs((1,2)))==Action.WAIT
    assert calls==[(0,0)]
    assert p.is_complete
    p.reset()
    assert not p._corner_active

def test_no_trigger_while_base_moves(monkeypatch):
    monkeypatch.setattr(CutShortDFS,'select_action',lambda self,o: Action.RIGHT)
    p=Corner()
    assert p.select_action(obs((0,0)))==Action.RIGHT
    assert not p._corner_active

def test_corner_registered():
    assert canonical_algorithm_name('corner_left')=='corner'
    assert algorithm_result_label('corner','left')=='corner_L'

def test_cut_short_scans_once(monkeypatch):
    p=CutShortDFS();calls=[]
    monkeypatch.setattr(p,'_enclosed_components',lambda o: calls.append(1) or [])
    o=SimpleNamespace(trajectory=((0,0),),known_map_version=1)
    p._update_pruning(o);p._update_pruning(o)
    assert calls==[1]
