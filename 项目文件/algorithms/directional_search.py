"""Shared direction and known-map path helpers for directional search policies.

All helpers operate exclusively on AgentObservation. They never receive the
true GridMap, Environment, or the other agent's state.
"""

from __future__ import annotations

import random
from functools import lru_cache
from collections import deque
from collections.abc import Container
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


def sample_initial_heading(seed: int | None) -> Action:
    """Sample one cardinal starting heading using this agent's algorithm seed.

    A private RNG keeps heading initialization reproducible without consuming
    or changing any random stream used by the policy's other mechanisms.
    """
    return random.Random(seed).choice(_CLOCKWISE)


def action_between(source: Position, target: Position) -> Action:
    delta = (target[0] - source[0], target[1] - source[1])
    for action, candidate in ACTION_DELTAS.items():
        if delta == candidate:
            return action
    raise ValueError(f"Positions are not orthogonally adjacent: {source} -> {target}")


@lru_cache(maxsize=8)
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


@lru_cache(maxsize=8)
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



class PrivateKnownMapIndex:
    """Incremental indexes over one agent's private, monotonically learned map.

    The index is initialized from the observation once. In the simulator's
    normal one-decision-per-step flow, subsequent updates are derived only
    from the latest five-cell local observation. A skipped step or an
    incompatible observation falls back to a full private-map rebuild.

    ``free_cells`` and ``frontier_gain`` are private derived data: no true-map
    information or other-agent state is consulted.
    """

    __slots__ = (
        "states", "free_cells", "frontier_gain", "_version", "_step",
        "_is_pruned", "_affected",
    )

    def __init__(self) -> None:
        self.states: dict[Position, CellState] = {}
        self.free_cells: set[Position] = set()
        self.frontier_gain: dict[Position, int] = {}
        self._version: int | None = None
        self._step: int | None = None
        self._affected = None
        self._is_pruned = None

    @staticmethod
    def _neighbors(position: Position):
        x, y = position
        # Keep the same cardinal order used by the public frontier predicate.
        yield (x, y - 1)
        yield (x + 1, y)
        yield (x, y + 1)
        yield (x - 1, y)

    @staticmethod
    def _iter_initial_states(observation: AgentObservation):
        iterator = getattr(observation, "_iter_known_items", None)
        if callable(iterator):
            yield from iterator()
            return
        known_map = getattr(observation, "known_map", None)
        if known_map is not None:
            yield from known_map.items()
            return
        private_known = getattr(observation, "_known", None)
        if isinstance(private_known, dict):
            yield from private_known.items()
            return
        for cell in observation.known_cells:
            yield cell.position, cell.state

    def _gain(self, position: Position) -> int:
        is_pruned = self._is_pruned
        count = 0
        for neighbor in self._neighbors(position):
            if is_pruned is not None and is_pruned(neighbor):
                continue
            state = self.states.get(neighbor)
            if state is None or state is CellState.UNKNOWN:
                count += 1
        return count

    def _refresh(self, position: Position) -> None:
        is_pruned = self._is_pruned
        if (
            position not in self.free_cells
            or (is_pruned is not None and is_pruned(position))
        ):
            self.frontier_gain.pop(position, None)
            return
        gain = self._gain(position)
        if gain > 0:
            self.frontier_gain[position] = gain
        else:
            self.frontier_gain.pop(position, None)

    def _rebuild(self, observation: AgentObservation) -> None:
        self._affected = None  # Full rebuild, no incremental delta.
        if getattr(observation, "_static_verification", False):
            self.states = observation._known_map_snapshot
        else:
            self.states = dict(self._iter_initial_states(observation))
        self.free_cells = {
            position for position, state in self.states.items()
            if state is CellState.FREE
        }
        self.frontier_gain = {}
        self._is_pruned = getattr(observation, "is_pruned", None)
        for position in self.free_cells:
            self._refresh(position)
        self._version = int(getattr(observation, "known_map_version", 0))
        self._step = int(getattr(observation, "step", 0))

    def update(self, observation: AgentObservation) -> "PrivateKnownMapIndex":
        version = int(getattr(observation, "known_map_version", 0))
        step = int(getattr(observation, "step", 0))
        is_pruned = getattr(observation, "is_pruned", None)
        if self._version is None or self._is_pruned != is_pruned:
            self._rebuild(observation)
            return self
        if version == self._version:
            self._affected = ()
            self._step = step
            return self

        latest = getattr(observation, "latest_observation", None)
        cells = getattr(latest, "cells", None)
        # A single simulator step contributes at most five observed cells.
        # If the policy missed a step, the latest cross is not a complete delta.
        if (
            cells is None
            or self._step is None
            or step != self._step + 1
            or version < self._version
        ):
            self._rebuild(observation)
            return self

        delta = getattr(observation, "_new_cells", None)
        if (delta is not None and self.states is observation._known_map_snapshot
                and is_pruned is None and len(delta) == version - self._version):
            affected = set()
            # Every newly observed coordinate removes one unknown neighbour
            # from each adjacent old frontier. Newly free cells get their
            # final gain only after the entire cross has been incorporated.
            for cell in delta:
                for neighbor in self._neighbors(cell.position):
                    gain = self.frontier_gain.get(neighbor)
                    if gain is not None:
                        affected.add(neighbor)
                        if gain == 1:
                            del self.frontier_gain[neighbor]
                        else:
                            self.frontier_gain[neighbor] = gain - 1
            for cell in delta:
                if cell.state is CellState.FREE:
                    self.free_cells.add(cell.position)
                    self._refresh(cell.position)
                    affected.add(cell.position)
            self._affected = affected
            self._version, self._step = version, step
            return self
        if getattr(observation, "_static_verification", False):
            self._rebuild(observation)
            return self

        newly_seen = {
            tuple(cell.position) for cell in cells
            if tuple(cell.position) not in self.states
        }
        if version - self._version != len(newly_seen):
            self._rebuild(observation)
            return self

        affected: set[Position] = set()
        changed = False
        for cell in cells:
            position = tuple(cell.position)
            state = cell.state
            previous = self.states.get(position)
            if previous is state:
                continue
            changed = True
            self.states[position] = state
            if state is CellState.FREE:
                self.free_cells.add(position)
            else:
                self.free_cells.discard(position)
                self.frontier_gain.pop(position, None)
            affected.add(position)
            affected.update(self._neighbors(position))

        # If version advanced but the local observation did not contain all
        # new cells, do not trust a partial index: rebuild for exactness.
        if not changed and version != self._version:
            self._rebuild(observation)
            return self

        self._affected = affected
        for position in affected:
            self._refresh(position)
        self._version = version
        self._step = step
        return self

    def is_frontier(self, position: Position) -> bool:
        return position in self.frontier_gain


def known_free_bfs_first_frontier(
    free_cells: set[Position],
    frontier_cells: Container[Position],
    start: Position,
    heading: Action,
    handedness: str,
    *,
    excluded: set[Position] | None = None,
) -> list[Position] | None:
    """Return the first frontier in the original deterministic BFS visit order.

    The search terminates when the first qualifying node is discovered. This is
    exactly the first candidate that the previous full-tree implementation
    would select, while avoiding traversal of the rest of the known component.
    """
    if start not in free_cells:
        return None
    excluded = excluded if excluded is not None else set()
    deltas = tuple(ACTION_DELTAS[a] for a in relative_action_order(heading, handedness))
    queue = deque([start])
    parent: dict[Position, Position | None] = {start: None}
    while queue:
        current = queue.popleft()
        x, y = current
        for dx, dy in deltas:
            neighbor = (x + dx, y + dy)
            if neighbor in parent or neighbor not in free_cells:
                continue
            parent[neighbor] = current
            if neighbor in frontier_cells and neighbor not in excluded:
                return reconstruct_known_map_path(parent, neighbor)
            queue.append(neighbor)
    return None


def known_free_shortest_path(
    free_cells: set[Position],
    start: Position,
    goal: Position,
    heading: Action,
    handedness: str,
) -> list[Position] | None:
    """Find a shortest known-FREE route, stopping as soon as goal is found.

    Neighbor expansion order matches ``known_map_bfs_tree``; consequently the
    chosen shortest route and all tie breaks remain identical.
    """
    if start == goal:
        return [start]
    if start not in free_cells or goal not in free_cells:
        return None
    deltas = tuple(ACTION_DELTAS[a] for a in relative_action_order(heading, handedness))
    queue = deque([start])
    parent: dict[Position, Position | None] = {start: None}
    while queue:
        current = queue.popleft()
        x, y = current
        for dx, dy in deltas:
            neighbor = (x + dx, y + dy)
            if neighbor in parent or neighbor not in free_cells:
                continue
            parent[neighbor] = current
            if neighbor == goal:
                return reconstruct_known_map_path(parent, goal)
            queue.append(neighbor)
    return None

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
