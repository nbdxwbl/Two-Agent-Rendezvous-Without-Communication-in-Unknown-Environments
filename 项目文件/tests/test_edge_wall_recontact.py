from types import SimpleNamespace
import pytest
from tests.heading_helpers import with_heading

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
    policy=with_heading(cls(hand),heading.value);policy._wall_contacted=True
    candidates=[(a,ACTION_DELTAS[a]) for a in relative_action_order(heading,hand)
                if states[ACTION_DELTAS[a]] is CellState.FREE]
    chosen=policy._choose_frontier_candidate(obs,(0,0),candidates)[0]
    assert turn_action(chosen,hand) is heading
    # An unavailable/visited/pruned alignment target must not be forced.
    remaining=[c for c in candidates if c[0] is not chosen]
    assert policy._choose_frontier_candidate(obs,(0,0),remaining)==remaining[0]


def test_uploaded_step80_geometry_turns_down_without_overriding_navigation():
    policy=with_heading(Edge('left'),'right');policy._wall_contacted=True
    obs=SimpleNamespace(position=(31,24),known_state=lambda p:
        CellState.OBSTACLE if p==(32,24) else CellState.FREE)
    candidates=[(Action.UP,(31,23)),(Action.DOWN,(31,25))]
    assert policy._choose_frontier_candidate(obs,(31,24),candidates)==candidates[1]
    from algorithms.cut_dfs import CutDFS
    assert Edge._advance_route is CutDFS._advance_route
    assert Edge._select_backtrack_action is CutDFS._select_backtrack_action
    assert Edge._prepare_evacuation is CutDFS._prepare_evacuation


def test_current_edge_policy_replay_remains_legal_through_80_steps():
    # The old assertion replayed a historical uploaded prefix that is not part
    # of this repository and depended on temporarily restoring an obsolete
    # wall-turn implementation. Keep a reproducible simulator-level regression
    # instead: the current Edge policies must complete the same 80-step window
    # without attempting blocked moves or entering obstacle cells.
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    grid = load_movingai_map(
        root / "maps/benchmarks/movingai/random/random_low_32.map"
    )
    simulator = Simulator(
        grid, (18, 2), (27, 19), Edge("right"), Edge("left"),
        max_steps=1840, algorithm_seed=2026, retain_history=False,
    )
    simulator.initialize()

    for expected_step in range(1, 81):
        record = simulator.step()
        assert record.step == expected_step
        assert record.result_a.outcome.value == "moved"
        assert record.result_b.outcome.value == "moved"
        ax, ay = record.position_a_after
        bx, by = record.position_b_after
        assert simulator.grid_map.grid[ay, ax] == 0
        assert simulator.grid_map.grid[by, bx] == 0

    assert simulator.step_count == 80
    assert simulator.status.value == "running"
