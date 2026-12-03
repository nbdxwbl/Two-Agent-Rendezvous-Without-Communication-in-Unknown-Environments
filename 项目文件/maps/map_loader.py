"""Load and save Moving AI-style ASCII grid maps."""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

import numpy as np

from maps.grid_map import GridMap

DEFAULT_SYMBOL_MAPPING: dict[str, int] = {
    ".": 0,  # free
    "G": 0,  # free
    "@": 1,  # blocked / out of bounds
    "O": 1,  # blocked / out of bounds
    "T": 1,  # trees: blocked under this project's binary-grid assumption
}


def load_movingai_map(
    file_path: str | Path,
    *,
    symbol_mapping: Mapping[str, int] | None = None,
) -> GridMap:
    """Load a MovingAI ASCII map. S/W require an explicit model decision."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Map file does not exist: {path}")

    lines = path.read_text(encoding="utf-8-sig").splitlines()
    header: dict[str, str] = {}
    map_line_index: int | None = None
    for index, line in enumerate(lines):
        if line.strip().lower() == "map":
            map_line_index = index
            break
        stripped = line.strip()
        if stripped:
            parts = stripped.split(maxsplit=1)
            if len(parts) == 2:
                header[parts[0].lower()] = parts[1].strip()

    if map_line_index is None:
        raise ValueError(f"Invalid MovingAI map: missing 'map' line in {path.name}")
    if "height" not in header or "width" not in header:
        raise ValueError(f"Invalid MovingAI map header in {path.name}: width and height are required")
    try:
        height, width = int(header["height"]), int(header["width"])
    except ValueError as exc:
        raise ValueError(f"Map width/height must be integers: {path.name}") from exc
    if width <= 0 or height <= 0:
        raise ValueError(f"Map width and height must be positive: {path.name}")

    rows = lines[map_line_index + 1: map_line_index + 1 + height]
    if len(rows) != height:
        raise ValueError(f"Map height mismatch in {path.name}: expected {height}, found {len(rows)}")
    for row_index, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"Map width mismatch in {path.name}, row {row_index}: expected {width}, found {len(row)}"
            )

    mapping = dict(DEFAULT_SYMBOL_MAPPING)
    if symbol_mapping:
        for symbol, value in symbol_mapping.items():
            if not isinstance(symbol, str) or len(symbol) != 1:
                raise ValueError("Each map symbol key must be exactly one character.")
            if isinstance(value, bool) or value not in (0, 1):
                raise ValueError(f"Symbol mapping for {symbol!r} must be 0 or 1.")
            mapping[symbol] = int(value)

    try:
        raw = np.frombuffer("".join(rows).encode("ascii"), dtype=np.uint8).reshape(height, width)
    except UnicodeEncodeError as exc:
        raise ValueError(f"Non-ASCII map symbol in {path.name}") from exc

    lookup = np.full(256, 255, dtype=np.uint8)
    for symbol, value in mapping.items():
        try:
            code = symbol.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError("MovingAI map symbols must be ASCII characters.") from exc
        lookup[code[0]] = value

    converted = lookup[raw]
    if np.any(converted == 255):
        unknown_codes = np.unique(raw[converted == 255]).tolist()
        unknown_symbols = [bytes([code]).decode("ascii", errors="replace") for code in unknown_codes]
        raise ValueError(
            f"Unsupported map symbols in {path.name}: {unknown_symbols}. "
            "Pass an explicit symbol_mapping after deciding the terrain assumptions."
        )

    symbols = sorted({chr(int(code)) for code in np.unique(raw)})
    return GridMap(
        grid=converted,
        metadata={
            "format": "movingai_ascii_grid",
            "map_type": header.get("type", "unspecified"),
            "header": header,
            "original_symbols": symbols,
            "symbol_mapping": {key: mapping[key] for key in symbols},
        },
        source_path=path,
    )


def save_movingai_map(grid_map: GridMap, file_path: str | Path) -> Path:
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "type octile",
        f"height {grid_map.height}",
        f"width {grid_map.width}",
        "map",
        *grid_map.to_ascii_rows(),
    ]
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    return path
