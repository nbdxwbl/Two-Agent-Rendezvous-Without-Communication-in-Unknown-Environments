from __future__ import annotations

from algorithms.info_frontier import InformationGainFrontierPolicy
from algorithms.latency_frontier import LatencyFrontierPolicy
from examples.run_experiment import _make_policy
from experiments.experiment_config import ExperimentConfig
from simulation.records import Action, CellState
from tests.heading_helpers import with_heading


class Observation:
    def __init__(self, position, known, visited=(), version=1):
        self.position = position
        self._known = dict(known)
        self._visited = set(visited)
        self.known_map_version = version

    def known_state(self, position):
        return self._known.get(position)

    def has_visited(self, position):
        return position in self._visited


def test_info_prefers_higher_information_gain_per_known_map_distance():
    known = {
        (0, 0): CellState.FREE,
        (-1, 0): CellState.FREE,
        (-1, -1): CellState.UNKNOWN,
        (-2, 0): CellState.OBSTACLE,
        (-1, 1): CellState.OBSTACLE,
        (1, 0): CellState.FREE,
        (1, -1): CellState.OBSTACLE,
        (1, 1): CellState.OBSTACLE,
        (2, 0): CellState.FREE,
        (2, -1): CellState.UNKNOWN,
        (2, 1): CellState.UNKNOWN,
        (3, 0): CellState.UNKNOWN,
    }
    observation = Observation((0, 0), known, visited={(0, 0)})
    policy = with_heading(InformationGainFrontierPolicy("left"), "up")

    assert policy.select_action(observation) is Action.RIGHT
    assert policy.target == (2, 0)
    assert policy.get_config()["information_scope"] == "private_known_map_only"
    assert policy.get_config()["last_target_gain"] == 3


def test_lat_prefers_a_frontier_cluster_over_an_equal_distance_isolated_frontier():
    known = {
        (0, 0): CellState.FREE,
        (-1, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
        (3, 0): CellState.FREE,
        (4, 0): CellState.FREE,
        (5, 0): CellState.FREE,
        # Each candidate has an unknown northern neighbor and is a frontier.
        (-1, -1): CellState.UNKNOWN,
        (1, -1): CellState.UNKNOWN,
        (2, -1): CellState.UNKNOWN,
        (3, -1): CellState.UNKNOWN,
        (4, -1): CellState.UNKNOWN,
        (5, -1): CellState.UNKNOWN,
    }
    observation = Observation((0, 0), known, visited={(0, 0)})
    policy = with_heading(LatencyFrontierPolicy("left"), "up")

    assert policy.select_action(observation) is Action.RIGHT
    assert policy.target == (1, 0)
    config = policy.get_config()
    assert config["lookahead"] == 3
    assert config["information_scope"] == "private_known_map_only"
    assert config["plans_computed"] == 1


def test_info_and_lat_are_registered_and_configurable():
    info = with_heading(_make_policy({"name": "info", "handedness": "right"}), "down")
    lat = with_heading(_make_policy({
        "name": "lat",
        "handedness": "left",
        "lookahead": 2,
        "beam_width": 8,
        "candidate_limit": 6,
    }), "up")
    assert isinstance(info, InformationGainFrontierPolicy)
    assert info.handedness == "right"
    assert isinstance(lat, LatencyFrontierPolicy)
    assert lat.lookahead == 2
    assert lat.beam_width == 8
    assert lat.candidate_limit == 6


def test_info_and_lat_wait_for_mom_profiles_validate():
    for name in ("greedy", "info", "lat"):
        config = ExperimentConfig.load(f"configs/experiments/{name}_L_vs_wait.json")
        assert config.data["algorithms"]["agent_a"]["name"] == name
        assert config.data["algorithms"]["agent_b"]["name"] == "wait"


def test_latency_policy_falls_back_to_unvisited_known_free_cells_without_frontiers():
    known = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
        (0, -1): CellState.OBSTACLE,
        (0, 1): CellState.OBSTACLE,
        (1, -1): CellState.OBSTACLE,
        (1, 1): CellState.OBSTACLE,
        (2, -1): CellState.OBSTACLE,
        (2, 1): CellState.OBSTACLE,
        (3, 0): CellState.OBSTACLE,
    }
    observation = Observation((0, 0), known, visited={(0, 0)})
    policy = with_heading(LatencyFrontierPolicy("left"), "up")

    assert policy.select_action(observation) is Action.RIGHT
    assert policy.target in {(1, 0), (2, 0)}


def _run_private_policy(policy, free_cells, start, max_steps=2000):
    min_x = min(x for x, _ in free_cells) - 1
    max_x = max(x for x, _ in free_cells) + 1
    min_y = min(y for _, y in free_cells) - 1
    max_y = max(y for _, y in free_cells) + 1
    known = {}
    visited = {start}
    position = start
    version = 0

    def observe():
        nonlocal version
        for dx, dy in ((0, 0), (0, -1), (1, 0), (0, 1), (-1, 0)):
            cell = (position[0] + dx, position[1] + dy)
            state = (
                CellState.OBSTACLE
                if not (min_x <= cell[0] <= max_x and min_y <= cell[1] <= max_y)
                else CellState.FREE if cell in free_cells else CellState.OBSTACLE
            )
            if known.get(cell) is not state:
                version += 1
            known[cell] = state

    observe()
    policy.reset(seed=7)
    for _ in range(max_steps):
        action = policy.select_action(
            Observation(position, known, visited=visited, version=version)
        )
        if action is Action.WAIT:
            if policy.is_complete:
                break
            continue
        delta = {
            Action.UP: (0, -1),
            Action.RIGHT: (1, 0),
            Action.DOWN: (0, 1),
            Action.LEFT: (-1, 0),
        }[action]
        target = (position[0] + delta[0], position[1] + delta[1])
        assert known.get(target) is CellState.FREE
        assert target in free_cells
        position = target
        visited.add(position)
        observe()
    else:
        raise AssertionError("Policy did not complete within the test step limit")

    assert policy.is_complete
    assert visited == free_cells


def test_info_and_lat_exhaustively_visit_a_small_unknown_maze_without_unknown_moves():
    free_cells = {
        (x, y) for x in range(1, 8) for y in range(1, 8)
    }
    free_cells -= {(3, y) for y in range(2, 7) if y != 4}
    free_cells -= {(x, 5) for x in range(2, 7) if x != 5}
    start = (1, 1)

    _run_private_policy(with_heading(InformationGainFrontierPolicy("left"), "up"), free_cells, start)
    _run_private_policy(with_heading(LatencyFrontierPolicy("left"), "up"), free_cells, start)
