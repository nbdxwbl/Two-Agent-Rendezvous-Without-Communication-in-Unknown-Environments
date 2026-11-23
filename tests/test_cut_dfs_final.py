from __future__ import annotations

import ast
import json
from pathlib import Path

from tests.heading_helpers import with_heading

from algorithms.names import (
    algorithm_result_label,
    canonical_algorithm_name,
    handedness_from_alias,
    supported_algorithm_names,
)
from algorithms.cut_dfs import CutDFS


def test_cut_dfs_is_registered_and_constructible_with_short_evacuation():
    policy = with_heading(CutDFS(handedness="left"), "up")
    assert policy.name == "cut_dfs"
    assert hasattr(policy, "_evacuation_path")
    assert policy.get_config()["post_pruning_evacuation"] == "shortest_bfs_to_nearest_pending_dfs_ancestor"


def test_cut_dfs_alias_and_result_labels():
    assert canonical_algorithm_name("cut_dfs_left") == "cut_dfs"
    assert handedness_from_alias("cut_dfs_right") == "right"
    assert algorithm_result_label("cut_dfs", "left") == "cut_dfs_L"
    assert algorithm_result_label("cut_dfs", "right") == "cut_dfs_R"


def test_cut_dfs_config_profile_is_valid_json():
    path = Path("configs/experiments/cut_dfs_dual_left_right.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["algorithms"]["agent_a"]["name"] == "cut_dfs"
    assert data["algorithms"]["agent_b"]["name"] == "cut_dfs"


def test_removed_algorithm_names_are_not_supported():
    names = supported_algorithm_names()
    assert "chat" not in names
    assert "cut_short_dfs" not in names
    assert "conner_pro" not in names


def test_algorithm_package_init_has_no_literal_backslash_newline():
    source = Path("algorithms/__init__.py").read_text(encoding="utf-8")
    assert r"\n" not in source
    ast.parse(source)
