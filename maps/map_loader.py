"""Load and save Moving AI-style ASCII grid maps."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

from maps.grid_map import GridMap


# Moving AI / octile symbols used by common benchmark maps.
# Special terrain symbols S and W are intentionally not assigned by default:
# the research model must explicitly decide whether each is free or blocked.
DEFAULT_SYMBOL_MAPPING: dict[str, int] = {
    ".": 0,  # free
    "G": 0,  # free
    "@": 1,  # blocked
    "O": 1,  # blocked
    "T": 1,  # blocked
}


def load_movingai_map(
    file_path: str | Path,
    *,
    symbol_mapping: Mapping[str, int] | None = None,
) -> GridMap:
    """Load a Moving AI .map file into a binary GridMap.

    Args:
        file_path: Path to the .map file.
        symbol_mapping: Optional additional/overridden symbol mapping.
            Each value must be 0 (free) or 1 (blocked).
            Example: {"S": 0, "W": 1}. Choose this policy deliberately.

    Raises:
        FileNotFoundError: The map file does not exist.
        ValueError: Header, dimensions, row width, or symbols are invalid.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Map file does not exist: {path}")

    text = path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()

    header: dict[str, str] = {}
    map_line_index: int | None = None

    for index, line in enumerate(lines):
        if line.strip().lower() == "map":
            map_line_index = index
            break

        stripped = line.strip()
        if not stripped:
            continue

        parts = stripped.split(maxsplit=1)
        if len(parts) == 2:
            header[parts[0].lower()] = parts[1].strip()

    if map_line_index is None:
        raise ValueError(f"Invalid Moving AI map: missing 'map' line in {path.name}")

    if "height" not in header or "width" not in header:
        raise ValueError(
            f"Invalid Moving AI map header in {path.name}: "
            "both height and width are required."
        )

    try:
        height = int(header["height"])
        width = int(header["width"])
    except ValueError as exc:
        raise ValueError(f"Map width/height must be integers: {path.name}") from exc

    if width <= 0 or height <= 0:
        raise ValueError(f"Map width and height must be positive: {path.name}")

    rows = lines[map_line_index + 1: map_line_index + 1 + height]

    if len(rows) != height:
        raise ValueError(
            f"Map height mismatch in {path.name}: header says {height}, "
            f"but only {len(rows)} map rows were found."
        )

    for row_index, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"Map width mismatch in {path.name}, row {row_index}: "
                f"expected {width} characters, found {len(row)}."
            )

    mapping = dict(DEFAULT_SYMBOL_MAPPING)
    if symbol_mapping:
        for symbol, value in symbol_mapping.items():
            if not isinstance(symbol, str) or len(symbol) != 1:
                raise ValueError("Each map symbol key must be exactly one character.")
            if value not in (0, 1):
                raise ValueError(
                    f"Symbol mapping for {symbol!r} must be 0 (free) or 1 (blocked)."
                )
            mapping[symbol] = int(value)

    unknown_symbols = sorted({
        symbol
        for row in rows
        for symbol in row
        if symbol not in mapping
    })

    if unknown_symbols:
        raise ValueError(
            f"Unsupported map symbols in {path.name}: {unknown_symbols}. "
            "For special terrain, pass an explicit symbol_mapping, "
            "for example {'S': 0, 'W': 1}, according to the experiment's "
            "terrain assumptions."
        )

    grid = [
        [mapping[symbol] for symbol in row]
        for row in rows
    ]

    return GridMap(
        grid=grid,
        metadata={
            "format": "movingai_ascii_grid",
            "map_type": header.get("type", "unspecified"),
            "header": header,
            "original_symbols": sorted({symbol for row in rows for symbol in row}),
        },
        source_path=path,
    )


def save_movingai_map(grid_map: GridMap, file_path: str | Path) -> Path:
    """Save a binary GridMap as a Moving AI-style .map file.

    Binary output uses '.' for free cells and '@' for blocked cells.
    """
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
