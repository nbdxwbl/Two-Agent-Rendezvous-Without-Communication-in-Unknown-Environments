"""Outer-face extraction for Edge's private-map perimeter fallback.

The extraction flood fill treats the agent's own visited FREE cells as a
barrier and deliberately ignores every other cell state. In particular,
OBSTACLE, BOUNDARY, UNKNOWN, and unvisited FREE cells are all traversable by
the *identification flood*; this does not make them legal movement cells.
The returned candidate graph contains only visited, known-FREE cells joined
by real four-neighbor edges.

This module only identifies the outer-face route graph. It does not choose a
cruise branch or issue movement actions; those belong to the cruise controller.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from algorithms.directional_search import ACTION_DELTAS
from maps.base_map import Position
from simulation.records import Action, CellState


CARDINAL_ACTIONS = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)


@dataclass(frozen=True)
class OuterPerimeterGraph:
    """The part of the visited route graph incident to the exterior face.

    ``candidate_edges`` stores each undirected edge in canonical endpoint
    order. ``adjacency`` preserves a deterministic cardinal-neighbor order,
    but cruise decisions must apply the agent's relative handedness and
    heading rather than use coordinate order as a directional preference.
    Branches and degree-one dead ends are retained without filtering.
    """

    route_nodes: frozenset[Position]
    exterior_cells: frozenset[Position]
    candidate_nodes: frozenset[Position]
    candidate_edges: frozenset[tuple[Position, Position]]
    adjacency: dict[Position, tuple[Position, ...]]
    components: tuple[frozenset[Position], ...]

    @property
    def edge_count(self) -> int:
        return len(self.candidate_edges)

    @property
    def branch_nodes(self) -> frozenset[Position]:
        return frozenset(
            node for node, neighbors in self.adjacency.items()
            if len(neighbors) >= 3
        )

    @property
    def dead_end_nodes(self) -> frozenset[Position]:
        return frozenset(
            node for node, neighbors in self.adjacency.items()
            if len(neighbors) == 1
        )

    def neighbors(self, position: Position) -> tuple[Position, ...]:
        return self.adjacency.get(position, ())

    def degree(self, position: Position) -> int:
        return len(self.neighbors(position))

    def component_for(self, position: Position) -> frozenset[Position] | None:
        for component in self.components:
            if position in component:
                return component
        return None

    def contains_edge(self, source: Position, target: Position) -> bool:
        return _canonical_edge(source, target) in self.candidate_edges

    def exterior_on_hand(
        self, source: Position, target: Position, handedness: str
    ) -> bool:
        """Return whether exterior flood cells lie on the requested hand side.

        Coordinates use the project's screen convention (x right, y down).
        The edge must be a candidate edge. A bridge can have exterior on both
        sides, in which case either direction is valid for either hand.
        """
        if handedness not in {"left", "right"}:
            raise ValueError("handedness must be 'left' or 'right'")
        if not self.contains_edge(source, target):
            return False

        dx = target[0] - source[0]
        dy = target[1] - source[1]
        if abs(dx) + abs(dy) != 1:
            return False

        if handedness == "left":
            offset = (dy, -dx)
        else:
            offset = (-dy, dx)
        side_cells = (
            (source[0] + offset[0], source[1] + offset[1]),
            (target[0] + offset[0], target[1] + offset[1]),
        )
        return any(cell in self.exterior_cells for cell in side_cells)


def _canonical_edge(
    first: Position, second: Position
) -> tuple[Position, Position]:
    return (first, second) if first <= second else (second, first)


def _route_nodes_from_observation(observation) -> set[Position]:
    """Read this agent's own visited route, never the true map or other agent."""
    raw_visited = getattr(observation, "visited_cells", None)
    route_nodes: set[Position] = set()
    if raw_visited is not None:
        try:
            route_nodes.update(tuple(position) for position in raw_visited)
        except TypeError:
            route_nodes.clear()

    # Older/minimal observation doubles may expose trajectory but not the
    # visited-cell set. The real AgentObservation always exposes visited_cells.
    if not route_nodes:
        try:
            route_nodes.update(
                tuple(position) for position in observation.trajectory
            )
        except (AttributeError, TypeError):
            pass

    try:
        current = tuple(observation.position)
        route_nodes.add(current)
    except (AttributeError, TypeError):
        pass

    known_state = getattr(observation, "known_state", None)
    if not callable(known_state):
        # Without a private-state query, no cell can safely be promoted to a
        # movement node. Do not infer FREE from visitation or coordinates.
        return set()

    return {
        position for position in route_nodes
        if known_state(position) == CellState.FREE
    }


def _flood_exterior(route_nodes: set[Position]) -> set[Position]:
    """Flood a one-cell-padded local box, blocking only visited route cells.

    This is intentionally independent of CutDFS's Go-pruning flood fill:
    physical obstacles, observed boundaries, UNKNOWN cells, and unvisited FREE
    cells do not block this topological identification flood.
    """
    if not route_nodes:
        return set()

    min_x = min(x for x, _ in route_nodes) - 1
    max_x = max(x for x, _ in route_nodes) + 1
    min_y = min(y for _, y in route_nodes) - 1
    max_y = max(y for _, y in route_nodes) + 1

    exterior: set[Position] = set()
    queue: deque[Position] = deque()

    def enqueue_if_exterior(position: Position) -> None:
        if position in route_nodes or position in exterior:
            return
        exterior.add(position)
        queue.append(position)

    # Seed the complete virtual frame. It is a local topological device, not a
    # global map edge or a coordinate-based target.
    for x in range(min_x, max_x + 1):
        enqueue_if_exterior((x, min_y))
        enqueue_if_exterior((x, max_y))
    for y in range(min_y + 1, max_y):
        enqueue_if_exterior((min_x, y))
        enqueue_if_exterior((max_x, y))

    while queue:
        x, y = queue.popleft()
        for action in CARDINAL_ACTIONS:
            dx, dy = ACTION_DELTAS[action]
            neighbor = (x + dx, y + dy)
            if not (
                min_x <= neighbor[0] <= max_x
                and min_y <= neighbor[1] <= max_y
            ):
                continue
            enqueue_if_exterior(neighbor)

    return exterior


def _edge_side_cells(
    source: Position, target: Position
) -> tuple[tuple[Position, Position], tuple[Position, Position]]:
    """Return the two cells beside each side of a cardinal route edge."""
    dx = target[0] - source[0]
    dy = target[1] - source[1]
    if abs(dx) + abs(dy) != 1:
        raise ValueError(f"Non-adjacent route edge: {source} -> {target}")

    left = (dy, -dx)
    right = (-dy, dx)
    left_cells = (
        (source[0] + left[0], source[1] + left[1]),
        (target[0] + left[0], target[1] + left[1]),
    )
    right_cells = (
        (source[0] + right[0], source[1] + right[1]),
        (target[0] + right[0], target[1] + right[1]),
    )
    return left_cells, right_cells


def _build_components(
    adjacency: dict[Position, tuple[Position, ...]],
) -> tuple[frozenset[Position], ...]:
    unseen = set(adjacency)
    components: list[frozenset[Position]] = []

    # The seed order is only for reproducible representation. It is not a
    # cruise-target preference; the controller must select by reachability,
    # current heading, handedness, and branch history.
    for start in sorted(tuple(unseen)):
        if start not in unseen:
            continue
        unseen.remove(start)
        component = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in adjacency[current]:
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    component.add(neighbor)
                    queue.append(neighbor)
        components.append(frozenset(component))

    return tuple(components)


def extract_outer_perimeter(observation) -> OuterPerimeterGraph:
    """Extract every visited FREE route edge incident to the exterior face.

    Steps:
      1. Build the route barrier from the agent's own visited, known-FREE cells.
      2. Flood from a padded local frame, blocking only that route barrier.
      3. Keep a route edge if the exterior flood touches either side of it.
      4. Build the candidate movement graph from those FREE route edges.

    No simple-cycle, degree-two, no-branch, or no-dead-end requirement is
    imposed. Every movement node is a known-FREE visited cell, and every graph
    edge is a legal four-neighbor adjacency.
    """
    route_nodes = _route_nodes_from_observation(observation)
    exterior = _flood_exterior(route_nodes)

    candidate_edges: set[tuple[Position, Position]] = set()
    for source in route_nodes:
        for action in CARDINAL_ACTIONS:
            dx, dy = ACTION_DELTAS[action]
            target = (source[0] + dx, source[1] + dy)
            if target not in route_nodes or target <= source:
                continue
            left_cells, right_cells = _edge_side_cells(source, target)
            if any(
                cell in exterior for cell in (*left_cells, *right_cells)
            ):
                candidate_edges.add((source, target))

    adjacency_sets: dict[Position, set[Position]] = {}
    for source, target in candidate_edges:
        adjacency_sets.setdefault(source, set()).add(target)
        adjacency_sets.setdefault(target, set()).add(source)

    direction_order = {
        action: index for index, action in enumerate(CARDINAL_ACTIONS)
    }
    adjacency = {
        node: tuple(
            sorted(
                neighbors,
                key=lambda neighbor: direction_order[
                    _action_between(node, neighbor)
                ],
            )
        )
        for node, neighbors in adjacency_sets.items()
    }
    components = _build_components(adjacency)
    candidate_nodes = frozenset(adjacency)

    return OuterPerimeterGraph(
        route_nodes=frozenset(route_nodes),
        exterior_cells=frozenset(exterior),
        candidate_nodes=candidate_nodes,
        candidate_edges=frozenset(candidate_edges),
        adjacency=adjacency,
        components=components,
    )


def _action_between(source: Position, target: Position) -> Action:
    dx = target[0] - source[0]
    dy = target[1] - source[1]
    for action, delta in ACTION_DELTAS.items():
        if delta == (dx, dy):
            return action
    raise ValueError(f"Non-adjacent route nodes: {source} -> {target}")
