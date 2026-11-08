from types import SimpleNamespace
import numpy as np
import pytest
from algorithms.chat import Chat
from algorithms.names import canonical_algorithm_name, algorithm_result_label
from maps.grid_map import GridMap
from simulation.simulator import Simulator
from simulation.records import Action, CellState


def observation(position, step, agent='B', offset=(0,0)):
    free={(x+offset[0],offset[1]) for x in range(5)}
    return SimpleNamespace(position=position,step=step,agent_id=agent,
        known_state=lambda p:CellState.FREE if p in free else CellState.OBSTACLE)


def test_complete_known_map_gathers_without_peer_information():
    p=Chat(scout_steps=0)
    assert p.select_action(observation((0,0),0))==Action.RIGHT
    assert p.select_action(observation((1,0),1))==Action.RIGHT
    a=Chat(scout_steps=0)
    assert a.select_action(observation((4,0),0,'A'))==Action.WAIT
    assert a._certified
    assert a.select_action(observation((4,0),100,'A'))==Action.WAIT


def test_switch_exact_round_and_reset(monkeypatch):
    p=Chat(scout_steps=2)
    monkeypatch.setattr(p._scout,'select_action',lambda o:Action.UP)
    assert p.select_action(observation((0,0),1))==Action.UP
    assert p._phase=='scout'
    assert p.select_action(observation((0,0),2))==Action.RIGHT
    assert p._certified and p._corner_target==(4,0)
    p.reset()
    assert not p._certified and p._phase=='scout'


def test_translation_invariance():
    a,b=Chat(scout_steps=0),Chat(scout_steps=0)
    for step in range(5):
        assert a.select_action(observation((step,0),step))==b.select_action(observation((step+23,-11),step,offset=(23,-11)))


def test_old_name_is_compatibility_alias():
    from algorithms.conner_pro import ConnerPro
    assert ConnerPro.name=='corner_pro'
    assert canonical_algorithm_name('conner_pro')=='corner_pro'
    assert algorithm_result_label('conner_pro_right')=='corner_pro_R'


def test_small_connected_shapes_eventual_meeting():
    # All 3x3 occupancy patterns; each connected component of size>=2,
    # every distinct start for B with A at one fixed component cell.
    for mask in range(512):
        grid=GridMap(np.array([[(mask>>(y*3+x))&1 for x in range(3)] for y in range(3)]))
        for comp in grid.connected_components(4):
            cells=sorted(comp)
            for start in cells[1:]:
                s=Simulator(grid,cells[0],start,Chat(scout_steps=0),Chat(scout_steps=0),max_steps=max(1,len(cells)*(len(cells)-1)),retain_history=False).run()
                assert s.success,(mask,start)


@pytest.mark.parametrize('value',[-1,True,1.5])
def test_invalid_scout_budget(value):
    with pytest.raises(ValueError):Chat(scout_steps=value)


def test_unknown_map_is_completed_before_waiting():
    from experiments.single_agent_runner import run_single_agent_exploration
    grid=GridMap(np.zeros((4,5),dtype=int))
    policy=Chat(scout_steps=0)
    result=run_single_agent_exploration(grid,(0,0),policy,max_steps=380)
    assert result.completed
    assert policy._certified and policy._certified_cells==20
    assert result.final_position==(4,3)


def test_unknown_cells_prevent_premature_certification():
    policy=Chat(scout_steps=0)
    known={(0,0):CellState.FREE,(1,0):CellState.FREE,(-1,0):CellState.OBSTACLE,(0,-1):CellState.OBSTACLE,(0,1):CellState.OBSTACLE}
    obs=SimpleNamespace(position=(0,0),step=0,known_state=lambda p:known.get(p))
    assert policy.select_action(obs)==Action.RIGHT
    assert not policy._certified


def test_batch_names_distinguish_chat_scout_budgets():
    from pathlib import Path
    from tools.batch_experiment_manager import expand_cases, load_json
    base=load_json(Path('configs/experiments/chat_dual.json'))
    batch={'algorithm_pairs':[{'agent_a':{'name':'chat','scout_steps':h},'agent_b':{'name':'chat','scout_steps':h}} for h in [0,256]]}
    names=[c['experiment_name'] for c in expand_cases(batch,base)]
    assert names[0]!=names[1] and 's0' in names[0] and 's256' in names[1]
