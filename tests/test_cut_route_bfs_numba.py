import random

import pytest

from algorithms.cut_dfs import CutDFS, _njit
from algorithms.directional_search import known_free_shortest_path
from simulation.records import Action


@pytest.mark.skipif(_njit is None, reason="Numba optional accelerator is not installed")
def test_compiled_cut_route_bfs_matches_reference_for_random_graphs_and_ties():
    rng = random.Random(20261123)
    headings = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)
    for case in range(80):
        free = {(x, y) for y in range(14) for x in range(14) if rng.random() < 0.72}
        # Keep a connected backbone so random start/goal pairs are often reachable.
        for x in range(14):
            free.add((x, 7))
        start = rng.choice(tuple(free))
        goal = rng.choice(tuple(free))
        heading = headings[case % 4]
        handedness = "left" if case % 2 == 0 else "right"
        expected = known_free_shortest_path(free, start, goal, heading, handedness)

        policy = CutDFS(handedness)
        policy._incremental_cache_ready = True
        policy._known_free_cells_cache = set(free)
        policy._route_mask_dirty = True
        actual = policy._known_free_path(start, goal, heading)
        assert actual == expected


@pytest.mark.skipif(_njit is None, reason="Numba optional accelerator is not installed")
def test_compiled_cut_route_bfs_grows_private_mask_without_changing_path():
    free = {(x, 0) for x in range(60)} | {(59, y) for y in range(1, 60)}
    policy = CutDFS("right")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = set(free)
    policy._route_mask_dirty = True
    policy._rebuild_route_free_mask()
    first = policy._known_free_path((0, 0), (59, 59), Action.UP)
    expected = known_free_shortest_path(free, (0, 0), (59, 59), Action.UP, "right")
    assert first == expected

    # Simulate a newly observed extension beyond the current raster's right edge.
    new_cell = (policy._route_mask_origin[0] + policy._route_free_mask.shape[1] + 2,
                0)
    policy._known_free_cells_cache.add(new_cell)
    policy._update_route_free_mask(new_cell)
    assert policy._route_free_mask is not None
    assert policy._route_free_mask[
        new_cell[1] - policy._route_mask_origin[1],
        new_cell[0] - policy._route_mask_origin[0],
    ]


def test_cut_route_bfs_uses_reference_fallback_when_numba_is_unavailable(monkeypatch):
    import algorithms.cut_dfs as cut_module

    free = {(x, 0) for x in range(12)} | {(11, y) for y in range(1, 8)}
    policy = CutDFS("left")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = set(free)
    policy._route_mask_dirty = True
    monkeypatch.setattr(cut_module, "_njit", None)

    actual = policy._known_free_path((0, 0), (11, 7), Action.UP)
    expected = known_free_shortest_path(free, (0, 0), (11, 7), Action.UP, "left")
    assert actual == expected
