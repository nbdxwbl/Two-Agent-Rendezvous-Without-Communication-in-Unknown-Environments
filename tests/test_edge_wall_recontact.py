from types import SimpleNamespace
import pytest
from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.directional_search import ACTION_DELTAS, relative_action_order, turn_action
from simulation.records import Action, CellState
from simulation.simulator import Simulator
from maps.map_loader import load_movingai_map


@pytest.mark.parametrize('cls',[Edge,ExploreEdge])
@pytest.mark.parametrize('hand',['left','right'])
@pytest.mark.parametrize('heading',list(ACTION_DELTAS))
def test_front_wall_is_reacquired_on_configured_side(cls,hand,heading):
    states={d:CellState.FREE for d in ACTION_DELTAS.values()}
    states[(0,0)]=CellState.FREE
    states[ACTION_DELTAS[heading]]=CellState.OBSTACLE
    obs=SimpleNamespace(position=(0,0),known_state=states.get)
    policy=cls(hand,heading);policy._wall_contacted=True
    candidates=[(a,ACTION_DELTAS[a]) for a in relative_action_order(heading,hand)
                if states[ACTION_DELTAS[a]] is CellState.FREE]
    chosen=policy._choose_frontier_candidate(obs,(0,0),candidates)[0]
    assert turn_action(chosen,hand) is heading
    # An unavailable/visited/pruned alignment target must not be forced.
    remaining=[c for c in candidates if c[0] is not chosen]
    assert policy._choose_frontier_candidate(obs,(0,0),remaining)==remaining[0]


def test_uploaded_step80_geometry_turns_down_without_overriding_navigation():
    policy=Edge('left','right');policy._wall_contacted=True
    obs=SimpleNamespace(position=(31,24),known_state=lambda p:
        CellState.OBSTACLE if p==(32,24) else CellState.FREE)
    candidates=[(Action.UP,(31,23)),(Action.DOWN,(31,25))]
    assert policy._choose_frontier_candidate(obs,(31,24),candidates)==candidates[1]
    from algorithms.cut_dfs import CutDFS
    assert Edge._advance_route is CutDFS._advance_route
    assert Edge._select_backtrack_action is CutDFS._select_backtrack_action
    assert Edge._prepare_evacuation is CutDFS._prepare_evacuation


def test_replay_uploaded_prefix_then_correct_step80(monkeypatch):
    from pathlib import Path
    from algorithms.cut_dfs import CutDFS
    root=Path(__file__).resolve().parents[1]
    grid=load_movingai_map(root/'maps/benchmarks/movingai/random/random_low_32.map')
    simulator=Simulator(grid,(18,2),(27,19),Edge('right','up'),Edge('left','down'),max_steps=1840,algorithm_seed=2026)
    # Reproduce the uploaded pre-fix state without moving the correction's
    # expected location when earlier contacts are also corrected in a new run.
    with monkeypatch.context() as context:
        context.setattr(Edge,'_choose_frontier_candidate',CutDFS._choose_frontier_candidate)
        simulator.initialize()
        for _ in range(79):simulator.step()
    assert simulator.agent_b.position==(31,24)
    assert simulator.algorithm_b._heading is Action.RIGHT
    assert not simulator.algorithm_b._edge_active
    assert simulator.algorithm_b._route_path is None
    assert simulator.algorithm_b._evacuation_path is None
    record=simulator.step()
    assert record.step==80
    assert record.action_b is Action.DOWN
    assert record.position_b_after==(31,25)
    assert turn_action(simulator.algorithm_b._heading,'left') is Action.RIGHT
