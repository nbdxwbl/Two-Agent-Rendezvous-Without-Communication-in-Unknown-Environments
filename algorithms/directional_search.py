"""Shared direction and known-map path helpers for directional search policies.

All helpers operate exclusively on AgentObservation. They never receive the
true GridMap, Environment, or the other agent's state.
"""

from __future__ import annotations

from collections import deque
from typing import Iterable

from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState

ACTION_DELTAS: dict[Action, Position] = {
    Action.UP: (0, -1),
    Action.RIGHT: (1, 0),
    Action.DOWN: (0, 1),
    Action.LEFT: (-1, 0),
}

# Clockwise order in screen coordinates (x right, y down).
_CLOCKWISE = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)


def normalize_heading(value: Action | str) -> Action:
    try:
        heading = value if isinstance(value, Action) else Action(str(value).lower())
    except ValueError as exc:
        raise ValueError("initial_heading must be up, right, down, or left") from exc
    if heading is Action.WAIT:
        raise ValueError("WAIT cannot be used as an initial heading")
    return heading


def action_between(source: Position, target: Position) -> Action:
    delta = (target[0] - source[0], target[1] - source[1])
    for action, candidate in ACTION_DELTAS.items():
        if delta == candidate:
            return action
    raise ValueError(f"Positions are not orthogonally adjacent: {source} -> {target}")


def relative_action_order(heading: Action, handedness: str) -> tuple[Action, ...]:
    """Return L-F-R-B or R-F-L-B relative to the current heading."""
    if handedness not in {"left", "right"}:
        raise ValueError("handedness must be 'left' or 'right'")
    index = _CLOCKWISE.index(heading)
    forward = _CLOCKWISE[index]
    right = _CLOCKWISE[(index + 1) % 4]
    backward = _CLOCKWISE[(index + 2) % 4]
    left = _CLOCKWISE[(index - 1) % 4]
    if handedness == "left":
        return left, forward, right, backward
    return right, forward, left, backward


def known_free_neighbors(
    observation: AgentObservation,
    position: Position,
    heading: Action,
    handedness: str,
    *,
    include_back: bool = True,
) -> list[tuple[Action, Position]]:
    """List known-free neighbors in the requested relative direction order."""
    known = observation.known_map
    ordered = relative_action_order(heading, handedness)
    if not include_back:
        ordered = ordered[:3]
    x, y = position
    result: list[tuple[Action, Position]] = []
    for action in ordered:
        dx, dy = ACTION_DELTAS[action]
        target = (x + dx, y + dy)
        if known.get(target) is CellState.FREE:
            result.append((action, target))
    return result


def known_map_shortest_path(
    observation: AgentObservation,
    start: Position,
    goal: Position,
    heading: Action,
    handedness: str,
) -> list[Position] | None:
    """BFS path through already-known FREE cells; None means not connected."""
    if start == goal:
        return [start]
    known = observation.known_map
    if known.get(start) is not CellState.FREE or known.get(goal) is not CellState.FREE:
        return None

    queue = deque([start])
    parent: dict[Position, Position | None] = {start: None}
    while queue:
        current = queue.popleft()
        for action, neighbor in known_free_neighbors(
            observation, current, heading, handedness, include_back=True
        ):
            if neighbor in parent:
                continue
            parent[neighbor] = current
            if neighbor == goal:
                path = [goal]
                cursor = goal
                while parent[cursor] is not None:
                    cursor = parent[cursor]  # type: ignore[assignment]
                    path.append(cursor)
                path.reverse()
                return path
            queue.append(neighbor)
    return None



def local_frontier_candidates(
    candidates: Iterable[tuple[Action, Position]],
) -> list[tuple[Action, Position]]:
    """Return the ordered local frontier without changing direction priority.

    A local frontier candidate is a currently known-FREE neighbor that has
    not yet been discovered/visited by this policy. Callers filter those
    cells before passing them here. Keeping the input order intact preserves
    the exact L-F-R-B / R-F-L-B tie-breaking rule.
    """
    return list(candidates)


def forward_action(heading: Action) -> Action:
    """Absolute movement action corresponding to the current heading."""
    return heading


def turn_action(heading: Action, turn: str) -> Action:
    """Return the absolute direction after a 90-degree relative turn."""
    if turn not in {"left", "right"}:
        raise ValueError("turn must be 'left' or 'right'")
    index = _CLOCKWISE.index(heading)
    offset = -1 if turn == "left" else 1
    return _CLOCKWISE[(index + offset) % 4]

def wall_contact_decision(
    observation: AgentObservation,
    heading: Action,
    handedness: str,
) -> tuple[bool, Action | None]:
    """Detect contact with the wall-hand side or a blocked forward cell.

    Returns ``(contacted, alignment_action)``. If the desired hand-side
    neighbor is already a wall/boundary, contact is established without a
    movement. If the forward cell is blocked but the desired hand-side cell
    is free, the agent steps around the front wall to begin following it.
    A left-hand follower turns right; a right-hand follower turns left.
    """
    if handedness not in {"left", "right"}:
        raise ValueError("handedness must be 'left' or 'right'")

    known = observation.known_map
    x, y = observation.position
    hand_turn = "left" if handedness == "left" else "right"
    hand_direction = turn_action(heading, hand_turn)
    hdx, hdy = ACTION_DELTAS[hand_direction]
    hand_position = (x + hdx, y + hdy)
    hand_state = known.get(hand_position)
    if hand_state in {CellState.OBSTACLE, CellState.BOUNDARY}:
        return True, None

    fdx, fdy = ACTION_DELTAS[heading]
    forward_position = (x + fdx, y + fdy)
    forward_state = known.get(forward_position)
    if forward_state in {CellState.OBSTACLE, CellState.BOUNDARY}:
        # Move away from the front wall so it lies on the preferred hand side.
        alignment_turn = "right" if handedness == "left" else "left"
        alignment_action = turn_action(heading, alignment_turn)
        adx, ady = ACTION_DELTAS[alignment_action]
        alignment_position = (x + adx, y + ady)
        if known.get(alignment_position) is CellState.FREE:
            return True, alignment_action
        return True, None

    return False, None
