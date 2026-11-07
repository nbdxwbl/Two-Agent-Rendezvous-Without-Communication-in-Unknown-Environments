from __future__ import annotations

import numpy as np
import pytest

from algorithms.god_bfs import GodBFSAgentPolicy, GodBFSPlanner
from maps.grid_map import GridMap
from simulation.records import Action, LocalObservation, AgentObservation
from experiments.experiment_config import ExperimentConfig


def _obs(agent_id: str, step: int, position: tuple[int, int]) -> AgentObservation:
    local = LocalObservation(agent_id, step, position, tuple())
    return AgentObservation(
        agent_id=agent_id,
        step=step,
        position=position,
        known_cells=tuple(),
        visited_cells=tuple(),
        visit_counts=tuple(),
        trajectory=tuple(),
        latest_observation=local,
    )


def test_god_bfs_finds_optimal_same_cell_or_adjacent_meeting():
    # Open 5x3 grid: starts are (0, 1) and (4, 1). The earliest success is
    # after two synchronous steps, with both agents reaching (2, 1).
    grid = GridMap(np.zeros((3, 5), dtype=np.uint8))
    planner = GodBFSPlanner(grid, (0, 1), (4, 1))
    assert planner.plan.rendezvous_steps == 2
    assert planner.plan.route_a.goal == planner.plan.route_b.goal == (2, 1)
    assert planner.plan.route_a.path == ((0, 1), (1, 1), (2, 1))
    assert planner.plan.route_b.path == ((4, 1), (3, 1), (2, 1))


def test_god_bfs_uses_adjacent_endpoints_when_optimal():
    # Starts on opposite ends of a four-cell corridor: after one step they
    # occupy cells 1 and 2, which is a valid adjacent rendezvous.
    grid = GridMap(np.zeros((1, 4), dtype=np.uint8))
    planner = GodBFSPlanner(grid, (0, 0), (3, 0))
    assert planner.plan.rendezvous_steps == 1
    a, b = planner.plan.rendezvous_pair
    assert abs(a[0] - b[0]) + abs(a[1] - b[1]) <= 1


def test_agent_policy_follows_route_then_waits():
    grid = GridMap(np.zeros((3, 5), dtype=np.uint8))
    planner = GodBFSPlanner(grid, (0, 1), (4, 1))
    policy_a = GodBFSAgentPolicy(planner, "A")
    assert policy_a.select_action(_obs("A", 0, (0, 1))) is Action.RIGHT
    assert policy_a.select_action(_obs("A", 1, (1, 1))) is Action.RIGHT
    assert policy_a.select_action(_obs("A", 2, (2, 1))) is Action.WAIT


def test_god_bfs_rejects_disconnected_starts():
    grid = GridMap(np.array([[0, 1, 0]], dtype=np.uint8))
    with pytest.raises(ValueError, match="same four-connected component"):
        GodBFSPlanner(grid, (0, 0), (2, 0))


def test_god_bfs_accepts_clear_diagonal_rendezvous_at_step_zero():
    grid = GridMap(np.zeros((2, 2), dtype=np.uint8))
    planner = GodBFSPlanner(grid, (0, 0), (1, 1))
    assert planner.plan.rendezvous_steps == 0
    assert planner.plan.rendezvous_pair == ((0, 0), (1, 1))


def test_god_bfs_rejects_diagonal_pair_when_a_side_cell_is_blocked():
    raw = np.zeros((2, 2), dtype=np.uint8)
    raw[0, 1] = 1
    grid = GridMap(raw)
    planner = GodBFSPlanner(grid, (0, 0), (1, 1))
    # The initial diagonal is occluded; a later same/orthogonal rendezvous is required.
    assert planner.plan.rendezvous_steps >= 1


def test_god_bfs_requires_both_agents_in_config():
    valid = {
        "experiment_name": "god",
        "map": {"source": "movingai", "map_name": "x.map"},
        "scenario": {"connectivity": 4},
        "algorithms": {
            "agent_a": {"name": "god_bfs"},
            "agent_b": {"name": "dfs"}
        },
        "simulation": {"max_steps": "2n"}
    }
    with pytest.raises(ValueError, match="both agents must use god"):
        ExperimentConfig._validate(valid)


def _joint_state_bfs_optimum(grid: GridMap, start_a, start_b) -> int:
    """Independent tiny-map oracle over the Cartesian joint state space."""
    from collections import deque
    moves = ((0, 0), (0, -1), (1, 0), (0, 1), (-1, 0))
    queue = deque([(start_a, start_b, 0)])
    seen = {(start_a, start_b)}
    while queue:
        a, b, depth = queue.popleft()
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        if dx + dy <= 1:
            return depth
        if dx == 1 and dy == 1:
            side_a = (b[0], a[1])
            side_b = (a[0], b[1])
            if grid.is_free(side_a) and grid.is_free(side_b):
                return depth
        for da in moves:
            na = (a[0] + da[0], a[1] + da[1])
            if not grid.is_free(na):
                continue
            for db in moves:
                nb = (b[0] + db[0], b[1] + db[1])
                if not grid.is_free(nb) or (na, nb) in seen:
                    continue
                seen.add((na, nb))
                queue.append((na, nb, depth + 1))
    raise AssertionError("Joint state search found no rendezvous.")


def test_god_bfs_matches_joint_state_optimum_on_small_obstacle_maps():
    grids_and_starts = [
        (np.array([[0, 0, 0], [0, 1, 0], [0, 0, 0]], dtype=np.uint8), (0, 0), (2, 2)),
        (np.array([[0, 0, 1, 0], [1, 0, 1, 0], [0, 0, 0, 0]], dtype=np.uint8), (0, 2), (3, 0)),
        (np.zeros((3, 4), dtype=np.uint8), (0, 0), (3, 2)),
    ]
    for raw, start_a, start_b in grids_and_starts:
        grid = GridMap(raw)
        planner = GodBFSPlanner(grid, start_a, start_b)
        assert planner.plan.rendezvous_steps == _joint_state_bfs_optimum(
            grid, start_a, start_b
        )
