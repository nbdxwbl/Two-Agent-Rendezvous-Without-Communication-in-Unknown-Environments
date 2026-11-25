"""Regression coverage for packed component labels and observation caches."""

import numpy as np

from algorithms.cut_dfs import CutDFS
from maps.base_map import BaseMap
from maps.grid_map import GridMap
from simulation.environment import Environment
from simulation.records import CellState


def test_component_groups_keep_reference_order_including_thin_maps():
    rng = np.random.default_rng(2101)
    for shape in ((1, 13), (12, 1), (17, 23)):
        grid = GridMap(rng.integers(0, 2, shape, dtype=np.uint8)).immutable_copy()
        for connectivity in (4, 8):
            reference = BaseMap.connected_components(grid, connectivity)
            assert grid.connected_components(connectivity) == reference
            for label, group in enumerate(reference, 1):
                assert grid.component_info(group[-1], connectivity) == (label, len(group))


def test_cached_observations_follow_replaced_grid_and_keep_old_observation():
    grid = GridMap(np.zeros((3, 3), dtype=np.uint8)).immutable_copy()
    environment = Environment(grid)
    first = environment.observe((1, 1), observer_id="A", step=0)
    grid.grid = grid.grid.copy()
    grid.grid[1, 2] = 1
    second = environment.observe((1, 1), observer_id="B", step=1)
    assert first.cells[2].state is CellState.FREE
    assert second.cells[2].state is CellState.OBSTACLE
    grid.grid[1, 2] = 0
    assert environment.observe((1, 1), observer_id="B", step=2).cells == first.cells


def test_incremental_visibility_raster_matches_fresh_after_leftward_growth():
    policy = CutDFS("right")
    rows = {4: [13], -3: [17]}
    policy._incremental_cache_ready = True
    for x, y in [(13, 4), (-20, 4), (24, -3), (-50, -12)]:
        if x not in rows.setdefault(y, []):
            rows[y].append(x)
            policy._mark_visible_bit(x, y)
        expected = np.ones((22, 82), dtype=np.uint8)
        for row_y, xs in rows.items():
            for col in xs:
                expected[row_y + 14, col + 54] = 0
        actual = policy._unknown_raster(rows, -54, -14, 82, 22)
        np.testing.assert_array_equal(actual, expected)
