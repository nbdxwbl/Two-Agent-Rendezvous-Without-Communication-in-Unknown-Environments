from pathlib import Path

import numpy as np
import pytest

from maps.grid_map import GridMap
from maps.map_loader import load_movingai_map, save_movingai_map


def test_grid_map_counts_and_neighbors():
    grid = GridMap(np.array([[0, 1, 0], [0, 0, 0]], dtype=np.uint8))
    assert grid.free_cell_count == 5
    assert grid.blocked_cell_count == 1
    assert grid.free_neighbors((1, 1), 4) == [(2, 1), (0, 1)]
    assert grid.are_connected((0, 0), (2, 0), 4)


def test_disconnected_components_are_detected():
    grid = GridMap(np.array([[0, 1], [1, 0]], dtype=np.uint8))
    assert len(grid.connected_components(4)) == 2
    assert not grid.are_connected((0, 0), (1, 1), 4)
    assert grid.are_connected((0, 0), (1, 1), 8)


def test_movingai_round_trip(tmp_path: Path):
    original = GridMap(np.array([[0, 1, 0], [1, 0, 0]], dtype=np.uint8))
    path = save_movingai_map(original, tmp_path / "roundtrip.map")
    loaded = load_movingai_map(path)
    assert np.array_equal(original.grid, loaded.grid)
    assert loaded.width == 3 and loaded.height == 2


def test_special_symbols_need_explicit_mapping(tmp_path: Path):
    path = tmp_path / "special.map"
    path.write_text("type octile\nheight 1\nwidth 2\nmap\nSW\n", encoding="ascii")
    with pytest.raises(ValueError, match="Unsupported map symbols"):
        load_movingai_map(path)
    loaded = load_movingai_map(path, symbol_mapping={"S": 0, "W": 1})
    assert loaded.grid.tolist() == [[0, 1]]
