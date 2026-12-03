import numpy as np
import pytest

from maps.map_generator import generate_empty_map, generate_random_map


def test_generate_empty_map():
    grid_map = generate_empty_map(width=5, height=3)

    assert grid_map.grid.shape == (3, 5)
    assert grid_map.free_cell_count == 15
    assert grid_map.blocked_cell_count == 0


def test_random_map_is_reproducible():
    map_a = generate_random_map(20, 10, 0.25, seed=123)
    map_b = generate_random_map(20, 10, 0.25, seed=123)

    assert np.array_equal(map_a.grid, map_b.grid)


def test_random_map_has_expected_obstacle_count():
    grid_map = generate_random_map(10, 10, 0.20, seed=42)

    assert grid_map.blocked_cell_count == 20
    assert grid_map.free_cell_count == 80


def test_connected_map_generation():
    grid_map = generate_random_map(
        20,
        15,
        0.15,
        seed=42,
        ensure_connected=True,
        max_attempts=500,
    )

    assert len(grid_map.connected_components(4)) == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"width": 0, "height": 5, "obstacle_ratio": 0.2},
        {"width": 5, "height": -1, "obstacle_ratio": 0.2},
        {"width": 5, "height": 5, "obstacle_ratio": 1.0},
        {"width": 5, "height": 5, "obstacle_ratio": -0.1},
    ],
)
def test_random_map_rejects_invalid_parameters(kwargs):
    with pytest.raises(ValueError):
        generate_random_map(**kwargs)
