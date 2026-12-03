"""Validation and reproducible sampling of initial agent positions."""

from __future__ import annotations

from numbers import Integral
from typing import Sequence

import numpy as np

from maps.base_map import Connectivity, Position
from maps.grid_map import GridMap


class PositionValidationError(ValueError):
    """Raised when an initial position violates map or experiment constraints."""


def _normalize_position(position: Sequence[int], name: str) -> Position:
    if isinstance(position, (str, bytes)):
        raise PositionValidationError(
            f"{name} must be a two-element (x, y) coordinate."
        )

    try:
        if len(position) != 2:
            raise PositionValidationError(
                f"{name} must contain exactly two values: (x, y)."
            )
        x, y = position
    except TypeError as exc:
        raise PositionValidationError(
            f"{name} must be a two-element (x, y) coordinate."
        ) from exc

    if (
        isinstance(x, bool)
        or isinstance(y, bool)
        or not isinstance(x, Integral)
        or not isinstance(y, Integral)
    ):
        raise PositionValidationError(
            f"{name} coordinates must be integers; received {position!r}."
        )

    return int(x), int(y)


def validate_position(
    grid_map: GridMap,
    position: Sequence[int],
    *,
    name: str = "position",
) -> Position:
    """Validate one position and return its normalized (x, y) tuple."""
    normalized = _normalize_position(position, name)

    if not grid_map.is_in_bounds(normalized):
        raise PositionValidationError(
            f"{name} {normalized} is out of bounds. "
            f"Valid x: 0..{grid_map.width - 1}; "
            f"valid y: 0..{grid_map.height - 1}."
        )

    if not grid_map.is_free(normalized):
        raise PositionValidationError(
            f"{name} {normalized} is on a blocked cell."
        )

    return normalized


def validate_start_positions(
    grid_map: GridMap,
    start_a: Sequence[int],
    start_b: Sequence[int],
    *,
    require_distinct: bool = True,
    require_same_component: bool = False,
    connectivity: Connectivity = 4,
) -> bool:
    """Validate two agents' initial positions.

    Distinctness and same-connected-component are separate constraints.
    Neither is silently assumed by the map itself.
    """
    position_a = validate_position(grid_map, start_a, name="start_a")
    position_b = validate_position(grid_map, start_b, name="start_b")

    if require_distinct and position_a == position_b:
        raise PositionValidationError(
            "start_a and start_b are identical, but require_distinct=True."
        )

    if connectivity not in (4, 8):
        raise PositionValidationError("connectivity must be 4 or 8.")

    if require_same_component and not grid_map.are_connected(
        position_a,
        position_b,
        connectivity,
    ):
        raise PositionValidationError(
            f"start_a {position_a} and start_b {position_b} are not connected "
            f"under {connectivity}-connectivity."
        )

    return True


def sample_start_positions(
    grid_map: GridMap,
    *,
    count: int = 2,
    seed: int | None = None,
    require_distinct: bool = True,
    require_same_component: bool = False,
    connectivity: Connectivity = 4,
) -> list[Position]:
    """Sample legal initial positions reproducibly.

    If require_same_component=True, a connected component with enough cells
    is selected first, then positions are sampled from that component.
    """
    if isinstance(count, bool) or not isinstance(count, Integral) or count <= 0:
        raise ValueError("count must be a positive integer.")
    count = int(count)

    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8.")

    rng = np.random.default_rng(seed)

    if require_same_component:
        # Immutable cached groups preserve the exact historical BFS ordering,
        # so seeded sampling remains reproducible while repeated scenarios do
        # not rebuild every component or allocate nested coordinate lists.
        components = grid_map.connected_component_index_groups(connectivity)
        eligible_components = [
            component
            for component in components
            if (component.size >= count if require_distinct else component.size >= 1)
        ]
        if not eligible_components:
            raise PositionValidationError(
                f"No connected component contains enough free cells for "
                f"{count} distinct starting positions."
            )
        component_index = int(rng.integers(0, len(eligible_components)))
        candidates = eligible_components[component_index]
    else:
        candidates = grid_map.free_positions()

    if len(candidates) == 0:
        raise PositionValidationError("The map contains no free cells.")

    if require_distinct and len(candidates) < count:
        raise PositionValidationError(
            f"Cannot sample {count} distinct positions from "
            f"{len(candidates)} available free cells."
        )

    indices = rng.choice(
        len(candidates),
        size=count,
        replace=not require_distinct,
    )

    if require_same_component:
        width = grid_map.width
        positions = [
            (int(candidates[int(index)] % width), int(candidates[int(index)] // width))
            for index in indices
        ]
    else:
        positions = [tuple(candidates[int(index)]) for index in indices]

    # Validate each sampled cell. Distinctness is guaranteed by the sampling
    # mode, and same-component sampling already draws both positions from the
    # same precomputed component; a second connectivity traversal is redundant.
    for position in positions:
        validate_position(grid_map, position)

    return positions
