"""Canonical short names used in configs, metadata, and result directories."""
from __future__ import annotations

_ALIASES = {
    "dfs_left": "dfs",
    "dfs_right": "dfs",
    "bfs_left": "bfs",
    "bfs_right": "bfs",
    "greedy_frontier": "greedy",
    "greedy_frontier_left": "greedy",
    "greedy_frontier_right": "greedy",
    "greedy_left": "greedy",
    "greedy_right": "greedy",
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
    "demo", "wait", "cut_dfs",
}


def canonical_algorithm_name(name: str) -> str:
    """Normalize legacy/verbose names to the project's short identifiers."""
    value = str(name).strip().lower()
    return _ALIASES.get(value, value)


def handedness_from_alias(name: str) -> str | None:
    """Infer handedness only for recognized algorithm aliases, not arbitrary names."""
    value = str(name).strip().lower()
    if value in {
        "dfs_left", "bfs_left", "greedy_left", "greedy_frontier_left",
        "short_dfs_left", "dfs_shortest_left", "dfs_shortest_backtracking_left",
        "cut_dfs_left",
    }:
        return "left"
    if value in {
        "dfs_right", "bfs_right", "greedy_right", "greedy_frontier_right",
        "short_dfs_right", "dfs_shortest_right", "dfs_shortest_backtracking_right",
        "cut_dfs_right",
    }:
        return "right"
    return None


def supported_algorithm_names() -> set[str]:
    return CANONICAL_ALGORITHMS | set(_ALIASES)


def algorithm_result_label(name: str, handedness: str | None = None) -> str:
    """Return the short result label, including uppercase left/right suffix."""
    raw = str(name).strip().lower()
    base = canonical_algorithm_name(raw)
    hand = (handedness or handedness_from_alias(raw) or "").strip().lower()
    if base.endswith(("_l", "_r")):
        return f"{base[:-2]}_{base[-1].upper()}"
    suffix = {"left": "L", "right": "R"}.get(hand)
    if suffix:
        return f"{base}_{suffix}"
    return base
