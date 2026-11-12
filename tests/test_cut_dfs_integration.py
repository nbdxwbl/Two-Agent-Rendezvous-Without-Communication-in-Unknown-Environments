import json
from pathlib import Path

from algorithms.cut_dfs import CutDFS
from algorithms.names import (
    algorithm_result_label,
    canonical_algorithm_name,
    handedness_from_alias,
)
from examples.run_experiment import _make_policy


def test_cut_dfs_is_registered_and_constructible():
    policy = _make_policy({"name": "cut_dfs", "handedness": "right"})
    assert isinstance(policy, CutDFS)
    assert policy.name == "cut_dfs"
    assert policy.handedness == "right"


def test_cut_dfs_alias_and_result_labels():
    assert canonical_algorithm_name("cut_dfs_left") == "cut_dfs"
    assert handedness_from_alias("cut_dfs_right") == "right"
    assert algorithm_result_label("cut_dfs", "left") == "cut_dfs_L"
    assert algorithm_result_label("cut_dfs", "right") == "cut_dfs_R"
    assert canonical_algorithm_name("cut_short_dfs") == "cut_short_dfs"


def test_cut_dfs_config_profile_is_valid_json():
    path = Path("configs/experiments/cut_dfs_dual_left_right.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["algorithms"]["agent_a"]["name"] == "cut_dfs"
    assert data["algorithms"]["agent_b"]["name"] == "cut_dfs"


def test_removed_policy_variants_are_rejected_by_config_validation():
    import pytest
    from experiments.experiment_config import ExperimentConfig

    base = {
        "experiment_name": "removed-policy-check",
        "map": {"source": "generated", "width": 5, "height": 5, "obstacle_ratio": 0.1},
        "scenario": {"connectivity": 4},
        "algorithms": {
            "agent_a": {"name": "dfs"},
            "agent_b": {"name": "dfs"},
        },
        "simulation": {"max_steps": 20},
    }
    for removed_name in ("chat", "cut_short_dfs", "corner_pro", "conner_pro"):
        config = json.loads(json.dumps(base))
        config["algorithms"]["agent_a"]["name"] = removed_name
        config["algorithms"]["agent_b"]["name"] = removed_name
        with pytest.raises(ValueError, match="Unsupported algorithms"):
            ExperimentConfig._validate(config)
