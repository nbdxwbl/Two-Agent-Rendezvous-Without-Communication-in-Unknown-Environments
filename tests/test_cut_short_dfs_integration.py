from __future__ import annotations

import ast
import json
from pathlib import Path

from algorithms.names import (
    algorithm_result_label,
    canonical_algorithm_name,
    handedness_from_alias,
)
from algorithms.cut_short_dfs import CutShortDFS


def test_cut_short_dfs_is_registered_and_constructible():
    policy = CutShortDFS(handedness="left", initial_heading="up")
    assert policy.name == "cut_short_dfs"


def test_cut_short_dfs_alias_and_result_labels():
    assert canonical_algorithm_name("cut_short_dfs_left") == "cut_short_dfs"
    assert handedness_from_alias("cut_short_dfs_right") == "right"
    assert algorithm_result_label("cut_short_dfs", "left") == "cut_short_dfs_L"
    assert algorithm_result_label("cut_short_dfs", "right") == "cut_short_dfs_R"


def test_cut_short_dfs_config_profile_is_valid_json():
    path = Path("configs/experiments/cut_short_dfs_dual_left_right.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["algorithms"]["agent_a"]["name"] == "cut_short_dfs"
    assert data["algorithms"]["agent_b"]["name"] == "cut_short_dfs"


def test_algorithm_package_init_has_no_literal_backslash_newline():
    source = Path("algorithms/__init__.py").read_text(encoding="utf-8")
    assert r"\n" not in source
    ast.parse(source)
