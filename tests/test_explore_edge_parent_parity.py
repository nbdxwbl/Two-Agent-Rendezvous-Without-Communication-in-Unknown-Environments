"""Only free-space straight motion and explored-footprint following extend Edge."""
from types import SimpleNamespace
from pathlib import Path
import json
from tests.heading_helpers import with_heading

from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.directional_search import ACTION_DELTAS, known_free_neighbors
from maps.map_loader import load_movingai_map
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.records import Action, CellState, ObservationCell


def observation(states):
    return SimpleNamespace(position=(0,0),known_state=states.get,
        known_cells=tuple(ObservationCell(p,s) for p,s in states.items()),
        known_free_cells=tuple(p for p,s in states.items() if s is CellState.FREE),
        visited_cells=((0,0),),has_visited=lambda p:p==(0,0),known_map_version=len(states))


def test_all_initial_wall_layouts_match_edge_for_both_hands_and_headings():
    neighbors=[(x,y) for x in (-1,0,1) for y in (-1,0,1) if (x,y)!=(0,0)]
    for mask in range(1,256):
        states={(0,0):CellState.FREE}
        states.update({p:CellState.OBSTACLE if mask&(1<<i) else CellState.FREE
                       for i,p in enumerate(neighbors)})
        for hand in ('left','right'):
            for heading in ACTION_DELTAS:
                a=with_heading(Edge(hand),heading.value);b=with_heading(ExploreEdge(hand),heading.value)
                obs=observation(states)
                assert b.select_action(obs)==a.select_action(obs),(mask,hand,heading)
                assert b.search_stack==a.search_stack
                assert b._pruned_cells==a._pruned_cells


def test_random48_seed2026_first_move_matches_uploaded_edge():
    root=Path(__file__).resolve().parents[1]
    path=next((root/'configs/scenarios/movingai/random_medium_48').glob('*seed2026*.json'))
    scenario=json.loads(path.read_text())
    env=Environment(load_movingai_map(root/scenario['map_path']))
    p=tuple(scenario['agent_b_start']);agent=Agent('B',p)
    agent.update_observation(env.observe(p,observer_id='B',step=0));obs=agent.decision_view(0)
    assert obs.known_state((p[0],p[1]-1)) is CellState.OBSTACLE
    for hand in ('left','right'):
        assert with_heading(Edge(hand),'down').select_action(obs)==with_heading(ExploreEdge(hand),'down').select_action(obs)==Action.DOWN


def test_physical_wall_wins_over_stale_explored_region_override():
    states={(x,y):CellState.FREE for x in (-1,0,1) for y in (-1,0,1)}
    states[(0,-1)]=CellState.OBSTACLE
    for hand in ('left','right'):
        p=with_heading(ExploreEdge(hand),'down');p._wall_contacted=True
        p._previous_known_region={(0,1),(1,0),(-1,0)};p._explored_boundary_following=True
        obs=observation(states)
        candidates=known_free_neighbors(obs,(0,0),Action.DOWN,hand)
        assert p._choose_frontier_candidate(obs,(0,0),candidates)==with_heading(Edge(hand),'down')._choose_frontier_candidate(obs,(0,0),candidates)
        assert not p._explored_boundary_following


def test_lost_physical_wall_keeps_forward_motion():
    obs=observation({(x,y):CellState.FREE for x in (-1,0,1) for y in (-1,0,1)})
    p=with_heading(ExploreEdge('left'),'down');p._wall_contacted=True
    candidates=known_free_neighbors(obs,(0,0),Action.DOWN,'left')
    assert p._choose_frontier_candidate(obs,(0,0),candidates)[0] is Action.DOWN


def test_known_unvisited_footprint_can_be_followed_without_trajectory_contact():
    obs=observation({(x,y):CellState.FREE for x in (-2,-1,0,1,2) for y in (-2,-1,0,1,2)})
    p=with_heading(ExploreEdge('left'),'up')
    p._previous_known_region={(0,-1),(1,-1)} # observed, neither physically visited
    candidates=known_free_neighbors(obs,(0,0),Action.UP,'left')
    assert p._choose_frontier_candidate(obs,(0,0),candidates)==(Action.RIGHT,(1,0))


def test_backtracking_evacuation_and_perimeter_methods_are_inherited():
    for name in ('_select_backtrack_action','_advance_route','_prepare_evacuation',
                 '_update_pruning','_edge_action_from_current','_activate_edge_fallback'):
        assert getattr(ExploreEdge,name) is getattr(Edge,name)
