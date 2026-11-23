"""Behavior guards for snapshot and pruning performance changes."""
from collections import deque
from types import SimpleNamespace
import random

from algorithms.cut_dfs import CutDFS
from algorithms.explore_edge import ExploreEdge
from algorithms.dfs import DepthFirstExplorationPolicy
from maps.map_generator import generate_empty_map
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.records import CellState, ObservationCell
from simulation.simulator import Simulator


def test_observation_cache_keeps_old_snapshot_private_and_map_defensive():
    env = Environment(generate_empty_map(6, 4))
    agent = Agent('A', (1, 1))
    agent.update_observation(env.observe(agent.position, observer_id='A', step=0))
    old = agent.decision_view(0)
    first = old.known_cells
    assert first is old.known_cells
    assert old.visited_cell_count == len(old.visited_cells) == 1
    agent.position = (2, 1)
    agent.update_observation(env.observe(agent.position, observer_id='A', step=1))
    new = agent.decision_view(1)
    assert (3, 1) not in old.known_map
    assert (3, 1) in new.known_map
    copy = old.known_map
    copy.clear()
    assert old.known_cells == first and old.known_map


def test_pruning_mask_matches_coordinate_flood_reference():
    rng = random.Random(20261114)
    for _ in range(250):
        states = {(x, y): rng.choice(list(CellState))
                  for x in range(-3, 6) for y in range(-2, 5) if rng.random() < .7}
        visible = {p for p, s in states.items() if s is not CellState.UNKNOWN}
        visited = {p for p,s in states.items() if s is CellState.FREE and rng.random() < .5}
        pruned = {p for p in states if rng.random() < .2}
        xmin=min(x for x,y in visible)-1; xmax=max(x for x,y in visible)+1
        ymin=min(y for x,y in visible)-1; ymax=max(y for x,y in visible)+1
        water={(xmin,ymin)};queue=deque(water)
        while queue:
            for p in CutDFS._neighbors(queue.popleft()):
                x,y=p
                if xmin<=x<=xmax and ymin<=y<=ymax and p not in visible and p not in water:
                    water.add(p);queue.append(p)
        enclosed={(x,y) for x in range(xmin+1,xmax) for y in range(ymin+1,ymax)
                  if (x,y) not in visible and (x,y) not in water}
        captured={p for p,s in states.items() if s is CellState.FREE and p not in visited
                  and all(n in visible or n in enclosed for n in CutDFS._neighbors(p))}
        expected=(enclosed|captured)-pruned
        policy=CutDFS();policy._pruned_cells=pruned
        obs=SimpleNamespace(known_cells=tuple(ObservationCell(p,s) for p,s in states.items()),visited_cells=visited)
        groups=policy._enclosed_components(obs)
        assert set().union(*groups)==expected
        assert sum(map(len,groups))==len(expected)
        for group in groups:
            reached={next(iter(group))};queue=deque(reached)
            while queue:
                for n in CutDFS._neighbors(queue.popleft()):
                    if n in group and n not in reached:
                        reached.add(n);queue.append(n)
            assert reached==group


def test_explored_membership_matches_original_region():
    policy=ExploreEdge()
    policy._previous_known_region={(0,0),(1,0)}
    policy._pruned_cells={(2,0),(3,0),(4,0)}
    states={(2,0):CellState.FREE,(3,0):CellState.OBSTACLE}
    obs=SimpleNamespace(known_state=states.get)
    expected=policy._explored_region(obs)
    for x in range(-1,6):
        assert policy._is_explored_cell(obs,(x,0)) == ((x,0) in expected)


def test_pruning_flood_fill_skips_visited_only_changes_but_keeps_logical_checks():
    policy = CutDFS()
    calls = []
    policy._enclosed_components = lambda obs: calls.append(obs) or []
    observation = SimpleNamespace(
        known_map_version=7,
        visited_cell_count=1,
        position=(0, 0),
    )
    assert policy._update_pruning(observation) is False
    observation.visited_cell_count = 2
    assert policy._update_pruning(observation) is False
    assert len(calls) == 1
    assert policy._prune_checks == 2
    assert policy._prune_full_scans == 1


def test_summary_only_simulation_matches_recorded_simulation():
    grid = generate_empty_map(8, 8)
    recorded = Simulator(
        grid, (1, 1), (6, 6),
        DepthFirstExplorationPolicy("left"),
        DepthFirstExplorationPolicy("right"),
        max_steps=200, algorithm_seed=2026, retain_history=True,
    )
    summary_only = Simulator(
        grid, (1, 1), (6, 6),
        DepthFirstExplorationPolicy("left"),
        DepthFirstExplorationPolicy("right"),
        max_steps=200, algorithm_seed=2026, retain_history=False,
    )
    full_summary = recorded.run()
    light_summary = summary_only.run()

    for field in (
        "status", "success", "steps", "max_steps", "initial_distance",
        "final_distance", "map_width", "map_height", "map_free_cells",
        "agent_a", "agent_b",
    ):
        assert getattr(full_summary, field) == getattr(light_summary, field)
    assert recorded.agent_a.position == summary_only.agent_a.position
    assert recorded.agent_b.position == summary_only.agent_b.position
    assert recorded.step_records
    assert summary_only.step_records == []
