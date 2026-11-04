"""Unified binary occupancy-grid representation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from maps.base_map import BaseMap


@dataclass
class GridMap(BaseMap):
    """A binary 2-D occupancy grid.

    Values:
        0: free / traversable
        1: blocked / obstacle

    Coordinates are (x, y), while NumPy indexing is grid[y, x].
    """

    grid: np.ndarray
    metadata: dict[str, Any] = field(default_factory=dict)
    source_path: Path | None = None

    def __post_init__(self) -> None:
        array = np.asarray(self.grid)

        if array.ndim != 2:
            raise ValueError(
                f"GridMap requires a 2-D array; received {array.ndim}-D data."
            )
        if array.shape[0] == 0 or array.shape[1] == 0:
            raise ValueError("GridMap cannot have zero width or zero height.")
        if not np.isin(array, (0, 1)).all():
            raise ValueError("GridMap values must be binary: 0 (free) or 1 (blocked).")

        self.grid = array.astype(np.uint8, copy=True)
        self.metadata = dict(self.metadata)

        if self.source_path is not None:
            self.source_path = Path(self.source_path)

    def to_ascii_rows(self) -> list[str]:
        """Convert the binary grid to Moving AI-style ASCII rows."""
        return [
            "".join("." if int(value) == 0 else "@" for value in row)
            for row in self.grid
        ]

    def summary(self) -> dict[str, Any]:
        """Return basic, JSON-friendly map statistics."""
        total = self.width * self.height
        free = self.free_cell_count
        blocked = total - free
        component_count = len(self.connected_components(4))
        return {
            "width": self.width,
            "height": self.height,
            "total_cells": total,
            "free_cells": free,
            "blocked_cells": blocked,
            "obstacle_ratio": blocked / total,
            "connected_components_4": component_count,
            "fully_connected_4": component_count <= 1,
        }
