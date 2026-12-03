"""Basic open-grid and random-obstacle map generation."""

from __future__ import annotations

from numbers import Integral
from typing import Any

import numpy as np

from maps.grid_map import GridMap
from maps.base_map import Connectivity


def _validate_dimension(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return int(value)


def generate_empty_map(
    width: int,
    height: int,
    *,
    name: str = "empty_map",
    metadata: dict[str, Any] | None = None,
) -> GridMap:
    """Generate an entirely traversable map."""
    width = _validate_dimension(width, "width")
    height = _validate_dimension(height, "height")

    map_metadata = {
        "source": "generated",
        "generator": "generate_empty_map",
        "name": name,
    }
    if metadata:
        map_metadata.update(metadata)

    return GridMap(
        grid=np.zeros((height, width), dtype=np.uint8),
        metadata=map_metadata,
    )


def generate_random_map(
    width: int,
    height: int,
    obstacle_ratio: float,
    *,
    seed: int | None = None,
    ensure_connected: bool = False,
    connectivity: Connectivity = 4,
    min_free_cells: int = 1,
    max_attempts: int = 500,
    name: str = "random_map",
) -> GridMap:
    """Generate a binary grid with a requested obstacle ratio.

    The number of obstacles is round(width * height * obstacle_ratio).
    Sampling is without replacement, so the obstacle count is controlled.

    If ensure_connected=True, maps are regenerated until all free cells form
    one connected component under the selected connectivity. A finite attempt
    limit prevents an endless loop.
    """
    width = _validate_dimension(width, "width")
    height = _validate_dimension(height, "height")

    if not isinstance(obstacle_ratio, (int, float)) or isinstance(obstacle_ratio, bool):
        raise ValueError("obstacle_ratio must be a number between 0 and 1.")
    if not 0.0 <= float(obstacle_ratio) < 1.0:
        raise ValueError("obstacle_ratio must satisfy 0 <= ratio < 1.")

    if isinstance(min_free_cells, bool) or not isinstance(min_free_cells, Integral):
        raise ValueError("min_free_cells must be a non-negative integer.")
    min_free_cells = int(min_free_cells)

    total_cells = width * height
    if not 0 <= min_free_cells <= total_cells:
        raise ValueError("min_free_cells must be between 0 and width * height.")

    obstacle_count = int(round(total_cells * float(obstacle_ratio)))
    if total_cells - obstacle_count < min_free_cells:
        raise ValueError(
            "Requested obstacle_ratio leaves fewer than min_free_cells free cells."
        )

    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8.")
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, Integral) or max_attempts <= 0:
        raise ValueError("max_attempts must be a positive integer.")

    rng = np.random.default_rng(seed)
    attempts = int(max_attempts) if ensure_connected else 1

    for attempt in range(1, attempts + 1):
        grid = np.zeros(total_cells, dtype=np.uint8)
        if obstacle_count:
            obstacle_indices = rng.choice(
                total_cells,
                size=obstacle_count,
                replace=False,
            )
            grid[obstacle_indices] = 1

        grid_map = GridMap(
            grid=grid.reshape((height, width)),
            metadata={
                "source": "generated",
                "generator": "generate_random_map",
                "name": name,
                "seed": seed,
                "requested_obstacle_ratio": float(obstacle_ratio),
                "actual_obstacle_ratio": obstacle_count / total_cells,
                "obstacle_count": obstacle_count,
                "connectivity_constraint": connectivity if ensure_connected else None,
                "generation_attempt": attempt,
            },
        )

        if not ensure_connected or len(grid_map.connected_components(connectivity)) == 1:
            return grid_map

    raise RuntimeError(
        f"Could not generate a connected map after {max_attempts} attempts. "
        "Try a lower obstacle_ratio, a larger map, or a larger max_attempts."
    )
