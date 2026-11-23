"""Current sensor contract and single Go-style pruning rule."""
from types import SimpleNamespace
import numpy as np
import pytest
from algorithms.cut_dfs import CutDFS, _PrunedObservationView
from tests.heading_helpers import with_heading

from algorithms.explore_edge import ExploreEdge
from maps.grid_map import GridMap
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.records import CellState, ObservationCell, LocalObservation, Action


def obs(states, visited=(), trajectory=()):
    return SimpleNamespace(known_cells=tuple(ObservationCell(p,s) for p,s in states.items()),
                          known_state=states.get, visited_cells=tuple(visited),
                          has_visited=lambda p:p in visited, trajectory=trajectory,
                          position=(0,0),known_map_version=len(states))


def captured(states, pruned=(), trajectory=()):
    policy=CutDFS();policy._pruned_cells=set(pruned)
    return set().union(*policy._enclosed_components(obs(states,trajectory=trajectory)))


def test_sensor_and_private_map_expose_only_three_states():
    assert set(CellState.__members__)=={'UNKNOWN','FREE','OBSTACLE'}
    grid=np.zeros((4,4),dtype=int);grid[1,1]=1
    env=Environment(GridMap(grid));agent=Agent('A',(0,1))
    local=env.observe((0,1),observer_id='A',step=0)
    agent.update_observation(local);view=agent.decision_view(0)
    assert view.known_state((-1,1)) is view.known_state((1,1)) is CellState.OBSTACLE
    assert not hasattr(view,'known_boundaries')
    assert not hasattr(view,'environment')
    assert 'BOUNDARY' not in str(local.to_dict())
    assert 'known_boundary_markers' not in agent.statistics(15)


@pytest.mark.parametrize('old_state',['BOUNDARY',2])
def test_old_record_boundary_is_normalized_on_read(old_state):
    data=dict(observer_id='A',step=0,center=[0,0],cells=[dict(position=[-1,0],state=old_state)])
    restored=LocalObservation.from_dict(data)
    assert restored.cells[0].state is CellState.OBSTACLE
    assert restored.to_dict()['cells'][0]['state']=='OBSTACLE'


def test_free_and_wall_enclosure_capture_unknown_without_trajectory():
    ring={(x,y):CellState.FREE if (x+y)%2 else CellState.OBSTACLE
          for x in range(5) for y in range(5) if x in (0,4) or y in (0,4)}
    interior={(x,y) for x in range(1,4) for y in range(1,4)}
    assert interior <= captured(ring)
    assert captured(ring)==captured(ring,trajectory=((99,99),(100,99),(100,100)))


def test_open_liberty_prevents_capture_and_pruned_labels_cannot_seal_it():
    ring={(x,y):CellState.OBSTACLE for x in range(5) for y in range(5)
          if x in (0,4) or y in (0,4)}
    del ring[(2,0)]
    interior={(x,y) for x in range(1,4) for y in range(1,4)}
    assert not (interior & captured(ring))
    assert not (interior & captured(ring,pruned={(2,0)}))
    assert not (interior & captured(ring,trajectory=((2,0),)))


def test_known_free_zero_liberty_is_pruned_but_still_physically_free():
    states={(0,0):CellState.FREE,(-1,0):CellState.FREE,(1,0):CellState.OBSTACLE,
            (0,-1):CellState.FREE,(0,1):CellState.OBSTACLE}
    cells=captured(states)
    assert (0,0) in cells
    view=_PrunedObservationView(obs(states),cells)
    assert view.is_pruned((0,0))
    assert view.known_state((0,0)) is CellState.FREE
    assert (0,0) not in captured({p:s for p,s in states.items() if p!=(0,-1)})


def test_explore_edge_has_no_side_wall_boundary_exception():
    policy=with_heading(ExploreEdge(), 'up')
    states={(0,0):CellState.FREE,(0,-1):CellState.FREE,(1,0):CellState.OBSTACLE}
    assert not policy._is_open_straight_approach(obs(states),(0,0))
    del states[(1,0)]
    assert policy._is_open_straight_approach(obs(states),(0,0))
