"""Rendezvous and terminal-state rules, separate from movement execution."""

from __future__ import annotations

from typing import Any

from maps.base_map import Position
from simulation.environment import Environment
from simulation.records import SimulationStatus


def manhattan_distance(position_a: Position, position_b: Position) -> int:
    return abs(position_a[0] - position_b[0]) + abs(position_a[1] - position_b[1])


def _is_traversable(map_view: Any, position: Position) -> bool:
    """Support both the simulator Environment and the full GridMap oracle."""
    checker = getattr(map_view, "is_traversable", None)
    if callable(checker):
        return bool(checker(position))
    checker = getattr(map_view, "is_free", None)
    if callable(checker):
        return bool(checker(position))
    raise TypeError("map_view must expose is_traversable(position) or is_free(position)")


def check_rendezvous(
    position_a: Position,
    position_b: Position,
    map_view: Any | None = None,
) -> SimulationStatus | None:
    """Check same-cell, orthogonal, or clear diagonal rendezvous.

    A diagonal pair is successful only when both orthogonal side cells are
    traversable. This strict no-corner-cutting rule prevents a wall from
    separating the agents at a diagonal corner. Without a map view, diagonal
    visibility cannot be established and is not accepted.
    """
    dx = position_b[0] - position_a[0]
    dy = position_b[1] - position_a[1]
    if dx == 0 and dy == 0:
        return SimulationStatus.SUCCESS_SAME_CELL
    if abs(dx) + abs(dy) == 1:
        return SimulationStatus.SUCCESS_ADJACENT
    if abs(dx) == 1 and abs(dy) == 1 and map_view is not None:
        side_a = (position_a[0] + dx, position_a[1])
        side_b = (position_a[0], position_a[1] + dy)
        if _is_traversable(map_view, side_a) and _is_traversable(map_view, side_b):
            return SimulationStatus.SUCCESS_DIAGONAL
    return None


def check_static_reachability(
    environment: Environment,
    position_a: Position,
    position_b: Position,
) -> bool:
    return environment.are_connected(position_a, position_b)


def determine_status(
    environment: Environment,
    position_a: Position,
    position_b: Position,
    *,
    steps: int,
    max_steps: int,
) -> SimulationStatus:
    """Apply terminal priority: rendezvous, static unreachability, timeout."""
    rendezvous_status = check_rendezvous(position_a, position_b, environment)
    if rendezvous_status is not None:
        return rendezvous_status
    if not check_static_reachability(environment, position_a, position_b):
        return SimulationStatus.UNREACHABLE
    if steps >= max_steps:
        return SimulationStatus.TIMEOUT
    return SimulationStatus.RUNNING
