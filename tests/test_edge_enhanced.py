from pathlib import Path
from types import SimpleNamespace

from algorithms.edge import Edge
from simulation.records import CellState, Action
from tools.batch_experiment_manager import expand_cases, load_json
from experiments.experiment_config import ExperimentConfig
from examples.run_experiment import _make_policy


def test_return_crosses_virtual_pruning_with_private_physical_shortcut():
    free = {(0, 0), (1, 0), (2, 0), (2, 1)}
    raw = SimpleNamespace(
        position=(0, 0),
        known_map_version=1,
        known_state=lambda p: CellState.FREE if p in free else CellState.OBSTACLE,
        has_visited=lambda p: p != (2, 1),
    )
    view = SimpleNamespace(
        known_state=lambda p: CellState.OBSTACLE if p == (1, 0) else raw.known_state(p),
        has_visited=raw.has_visited,
    )
    policy = Edge()
    policy._physical_observation = raw
    # The return target is an actual pending DFS ancestor. Edge must preserve
    # CutDFS stack-target semantics while using the physical FREE shortcut.
    policy._pruned_cells = {(1, 0)}
    policy._stack = [(2, 0), (0, 0)]
    assert policy._select_backtrack_action(view, (0, 0)) == Action.RIGHT
    assert policy._route_target == (2, 0)
    assert policy._route_path == [(0, 0), (1, 0), (2, 0)]


def test_name_comes_from_final_parameters():
    base = load_json(Path("configs/experiments/edge_dual_left_right.json"))
    batch = {
        "algorithm_pairs": [
            {
                "name": "WRONG",
                "agent_a": {"name": "edge", "handedness": "right", "initial_heading": "up"},
                "agent_b": {"name": "edge", "handedness": "left", "initial_heading": "down"},
            }
        ]
    }
    name = expand_cases(batch, base)[0]["experiment_name"]
    assert "WRONG" not in name
    assert "edge_R_up_edge_L_down" in name


def test_edge_profile_is_registered_and_loadable():
    config = ExperimentConfig.load("configs/experiments/edge_dual_left_right.json")
    assert config.data["algorithms"]["agent_a"]["name"] == "edge"
    assert config.data["algorithms"]["agent_b"]["name"] == "edge"
    policy = _make_policy({"name": "edge_left", "initial_heading": "up"})
    assert isinstance(policy, Edge)
    assert policy.name == "edge"
