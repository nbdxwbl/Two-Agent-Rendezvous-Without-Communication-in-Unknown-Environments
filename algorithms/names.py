"""Canonical short names used in configs, metadata, and result directories."""
from __future__ import annotations

_ALIASES = {
    "fbe_bt": "FBE-BT",
    "fbe-bt": "FBE-BT",
    "away_left": "away",
    "away_right": "away",
    "edge_left": "edge",
    "edge_right": "edge",
    "explore_edge_left": "explore_edge",
    "explore_edge_right": "explore_edge",
    "dfs_left": "dfs",
    "dfs_right": "dfs",
    "bfs_left": "bfs",
    "bfs_right": "bfs",
    "greedy_frontier": "greedy",
    "greedy_frontier_left": "greedy",
    "greedy_frontier_right": "greedy",
    "greedy_left": "greedy",
    "greedy_right": "greedy",
    "info_frontier": "info",
    "info_left": "info",
    "info_right": "info",
    "lat_frontier": "lat",
    "lat_left": "lat",
    "lat_right": "lat",
    "short_dfs_left": "short_dfs",
    "short_dfs_right": "short_dfs",
    "cut_dfs_left": "cut_dfs",
    "cut_dfs_right": "cut_dfs",
    "dfs_shortest": "short_dfs",
    "dfs_shortest_backtracking": "short_dfs",
    "dfs_shortest_left": "short_dfs",
    "dfs_shortest_right": "short_dfs",
    "dfs_shortest_backtracking_left": "short_dfs",
    "dfs_shortest_backtracking_right": "short_dfs",
    "god_bfs": "god",
    "god_bfs_oracle": "god",
    "random_walk": "random",
    "scripted_demo": "demo",
}

CANONICAL_ALGORITHMS = {
    "dfs", "bfs", "greedy", "short_dfs", "god", "random",
    "demo", "wait", "cut_dfs", "edge", "explore_edge", "away",
    "info", "lat", "FBE-BT",
}


def canonical_algorithm_name(name: str) -> str:
    value = str(name).strip().lower()
    return _ALIASES.get(value, value)


def handedness_from_alias(name: str) -> str | None:
    value = str(name).strip().lower()
    if value in {
        "dfs_left", "bfs_left", "greedy_left", "greedy_frontier_left",
        "info_left",
        "lat_left",
        "short_dfs_left", "dfs_shortest_left", "dfs_shortest_backtracking_left",
        "cut_dfs_left", "edge_left", "explore_edge_left", "away_left",
    }:
        return "left"
    if value in {
        "dfs_right", "bfs_right", "greedy_right", "greedy_frontier_right",
        "info_right",
        "lat_right",
        "short_dfs_right", "dfs_shortest_right", "dfs_shortest_backtracking_right",
        "cut_dfs_right", "edge_right", "explore_edge_right", "away_right",
    }:
        return "right"
    return None


def supported_algorithm_names() -> set[str]:
    return CANONICAL_ALGORITHMS | set(_ALIASES)


def algorithm_result_label(name: str, handedness: str | None = None) -> str:
    raw = str(name).strip().lower()
    base = canonical_algorithm_name(raw)
    if base == "FBE-BT":
        return base
    hand = (handedness or handedness_from_alias(raw) or "").strip().lower()
    if base.endswith(("_l", "_r")):
        return f"{base[:-2]}_{base[-1].upper()}"
    suffix = {"left": "L", "right": "R"}.get(hand)
    return f"{base}_{suffix}" if suffix else base
