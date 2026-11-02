"""Rendezvous and terminal-state rules, separate from movement execution."""

from __future__ import annotations

from maps.base_map import Position
from simulation.environment import Environment
from simulation.records import SimulationStatus


def manhattan_distance(position_a: Position, position_b: Position) -> int:
    return abs(position_a[0] - position_b[0]) + abs(position_a[1] - position_b[1])


def check_rendezvous(
    position_a: Position,
    position_b: Position,
) -> SimulationStatus | None:
    distance = manhattan_distance(position_a, position_b)
    if distance == 0:
        return SimulationStatus.SUCCESS_SAME_CELL
    if distance == 1:
        return SimulationStatus.SUCCESS_ADJACENT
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
    rendezvous_status = check_rendezvous(position_a, position_b)
    if rendezvous_status is not None:
        return rendezvous_status
    if not check_static_reachability(environment, position_a, position_b):
        return SimulationStatus.UNREACHABLE
    if steps >= max_steps:
        return SimulationStatus.TIMEOUT
    return SimulationStatus.RUNNING
