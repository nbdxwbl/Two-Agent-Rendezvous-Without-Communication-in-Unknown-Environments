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
    known_state = observation.known_state
    ordered = relative_action_order(heading, handedness)
    if not include_back:
        ordered = ordered[:3]
    x, y = position
    result: list[tuple[Action, Position]] = []
    for action in ordered:
        dx, dy = ACTION_DELTAS[action]
        target = (x + dx, y + dy)
        if known_state(target) is CellState.FREE:
            result.append((action, target))
    return result


def known_map_distance_field(
    observation: AgentObservation,
    start: Position,
    goal: Position,
) -> dict[Position, int] | None:
    """Build distances outward from ``goal`` until ``start`` is discovered.

    Only already-known FREE cells are traversed. Stopping when ``start`` is
    discovered is sufficient: every cell at a smaller distance has already
    been assigned a distance, which is all a shortest-path next-step query
    needs. The field can be reused as the agent follows the route while its
    private map remains unchanged.
    """
    if start == goal:
        return {goal: 0}
    known_state = observation.known_state
    if known_state(start) is not CellState.FREE or known_state(goal) is not CellState.FREE:
        return None

    queue = deque([goal])
    distance: dict[Position, int] = {goal: 0}
    found = False
    while queue and not found:
        current = queue.popleft()
        next_distance = distance[current] + 1
        x, y = current
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            neighbor = (x + dx, y + dy)
            if neighbor in distance or known_state(neighbor) is not CellState.FREE:
                continue
            distance[neighbor] = next_distance
            if neighbor == start:
                found = True
                break
            queue.append(neighbor)

    return distance if start in distance else None


def next_step_from_distance_field(
    observation: AgentObservation,
    current: Position,
    goal: Position,
    heading: Action,
    handedness: str,
    distance: dict[Position, int],
) -> tuple[Action, Position] | None:
    """Choose the first priority-ordered neighbor that reduces goal distance.

    Greedy descent over exact BFS distances returns a shortest path. Applying
    the same fixed relative action order as the original forward BFS preserves
    its shortest-path tie-breaking rule.
    """
    if current == goal:
        return None
    current_distance = distance.get(current)
    if current_distance is None:
        return None
    known_state = observation.known_state
    for action in relative_action_order(heading, handedness):
        dx, dy = ACTION_DELTAS[action]
        neighbor = (current[0] + dx, current[1] + dy)
        if (
            known_state(neighbor) is CellState.FREE
            and distance.get(neighbor) == current_distance - 1
        ):
            return action, neighbor
    return None


def known_map_shortest_path(
    observation: AgentObservation,
    start: Position,
    goal: Position,
    heading: Action,
    handedness: str,
) -> list[Position] | None:
    """Shortest path through known FREE cells with the original tie order."""
    if start == goal:
        return [start]
    distance = known_map_distance_field(observation, start, goal)
    if distance is None:
        return None

    path = [start]
    current = start
    while current != goal:
        next_step = next_step_from_distance_field(
            observation, current, goal, heading, handedness, distance
        )
        if next_step is None:
            return None
        _, current = next_step
        path.append(current)
    return path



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
    neighbor is already a wall, contact is established without a
    movement. If the forward cell is blocked but the desired hand-side cell
    is free, the agent steps around the front wall to begin following it.
    A left-hand follower turns right; a right-hand follower turns left.
    """
    if handedness not in {"left", "right"}:
        raise ValueError("handedness must be 'left' or 'right'")

    known_state = observation.known_state
    x, y = observation.position
    hand_turn = "left" if handedness == "left" else "right"
    hand_direction = turn_action(heading, hand_turn)
    hdx, hdy = ACTION_DELTAS[hand_direction]
    hand_position = (x + hdx, y + hdy)
    hand_state = known_state(hand_position)
    if hand_state is CellState.OBSTACLE:
        return True, None

    fdx, fdy = ACTION_DELTAS[heading]
    forward_position = (x + fdx, y + fdy)
    forward_state = known_state(forward_position)
    if forward_state is CellState.OBSTACLE:
        # Move away from the front wall so it lies on the preferred hand side.
        alignment_turn = "right" if handedness == "left" else "left"
        alignment_action = turn_action(heading, alignment_turn)
        adx, ady = ACTION_DELTAS[alignment_action]
        alignment_position = (x + adx, y + ady)
        if known_state(alignment_position) is CellState.FREE:
            return True, alignment_action
        return True, None

    return False, None


def known_map_bfs_tree(
    observation: AgentObservation,
    start: Position,
    heading: Action,
    handedness: str,
) -> tuple[dict[Position, Position | None], dict[Position, int], tuple[Position, ...]]:
    """Build a shortest-path tree over this agent's known FREE cells.

    The returned visit order is deterministic. Equal-length routes are
    resolved by the same relative L-F-R-B / R-F-L-B order used by DFS/BFS.
    No ground-truth map or other-agent state is accessed.
    """
    if observation.known_state(start) is not CellState.FREE:
        return {}, {}, ()

    queue = deque([start])
    parent: dict[Position, Position | None] = {start: None}
    distance: dict[Position, int] = {start: 0}
    order: list[Position] = []
    neighbor_order = relative_action_order(heading, handedness)
    deltas = tuple(ACTION_DELTAS[action] for action in neighbor_order)
    known_state = observation.known_state

    while queue:
        current = queue.popleft()
        order.append(current)
        for dx, dy in deltas:
            neighbor = (current[0] + dx, current[1] + dy)
            if neighbor in parent:
                continue
            if known_state(neighbor) is not CellState.FREE:
                continue
            parent[neighbor] = current
            distance[neighbor] = distance[current] + 1
            queue.append(neighbor)

    return parent, distance, tuple(order)


def reconstruct_known_map_path(
    parent: dict[Position, Position | None],
    goal: Position,
) -> list[Position] | None:
    """Reconstruct a path from the BFS-tree root to ``goal``."""
    if goal not in parent:
        return None
    path = [goal]
    current = goal
    while parent[current] is not None:
        current = parent[current]  # type: ignore[assignment]
        path.append(current)
    path.reverse()
    return path


def is_known_frontier(observation: AgentObservation, position: Position) -> bool:
    """Return whether a known FREE cell borders an unpruned unknown cell.

    Ordinary observations do not expose ``is_pruned`` and retain the original
    behavior. The pruning observation proxy supplies it so a PRUNED UNKNOWN
    cell does not keep an adjacent FREE cell alive as a false frontier. The
    physical ``known_state`` is never rewritten to simulate an obstacle.
    """
    is_pruned = getattr(observation, "is_pruned", None)
    if is_pruned is not None and is_pruned(position):
        return False
    if observation.known_state(position) is not CellState.FREE:
        return False
    x, y = position
    for dx, dy in ACTION_DELTAS.values():
        neighbor = (x + dx, y + dy)
        if is_pruned is not None and is_pruned(neighbor):
            continue
        state = observation.known_state(neighbor)
        if state is None or state is CellState.UNKNOWN:
            return True
    return False
