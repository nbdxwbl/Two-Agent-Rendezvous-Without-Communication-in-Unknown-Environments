from pathlib import Path

import pytest

from maps.map_loader import load_movingai_map, save_movingai_map


def write_map(path: Path, rows: list[str]) -> Path:
    height = len(rows)
    width = len(rows[0])
    path.write_text(
        f"type octile\nheight {height}\nwidth {width}\nmap\n"
        + "\n".join(rows)
        + "\n",
        encoding="ascii",
    )
    return path


def test_load_simple_map_and_dimensions(tmp_path):
    path = write_map(tmp_path / "simple.map", [".@.", "..."])
    grid_map = load_movingai_map(path)

    assert grid_map.width == 3
    assert grid_map.height == 2
    assert grid_map.grid.tolist() == [[0, 1, 0], [0, 0, 0]]
    assert grid_map.free_cell_count == 5
    assert grid_map.blocked_cell_count == 1


def test_loader_rejects_unknown_symbols_by_default(tmp_path):
    path = write_map(tmp_path / "special.map", [".S", "@."])

    with pytest.raises(ValueError, match="Unsupported map symbols"):
        load_movingai_map(path)


def test_loader_accepts_explicit_special_symbol_policy(tmp_path):
    path = write_map(tmp_path / "special.map", [".S", "@W"])
    grid_map = load_movingai_map(
        path,
        symbol_mapping={"S": 0, "W": 1},
    )

    assert grid_map.grid.tolist() == [[0, 0], [1, 1]]


def test_loader_rejects_wrong_row_width(tmp_path):
    path = tmp_path / "bad_width.map"
    path.write_text(
        "type octile\nheight 2\nwidth 3\nmap\n...\n..\n",
        encoding="ascii",
    )

    with pytest.raises(ValueError, match="width mismatch"):
        load_movingai_map(path)


def test_save_and_reload_map(tmp_path):
    source = write_map(tmp_path / "source.map", [".@.", "..."])
    grid_map = load_movingai_map(source)

    saved_path = save_movingai_map(grid_map, tmp_path / "saved" / "roundtrip.map")
    reloaded = load_movingai_map(saved_path)

    assert reloaded.grid.tolist() == grid_map.grid.tolist()
