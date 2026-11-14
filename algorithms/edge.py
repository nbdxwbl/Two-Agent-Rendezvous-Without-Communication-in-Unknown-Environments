"""Private-map edge fallback with shortest approach and hand-following."""
from __future__ import annotations

from collections import deque

from algorithms.cut_dfs import CutDFS
from algorithms.directional_search import (
    ACTION_DELTAS,
    action_between,
    known_map_bfs_tree,
    reconstruct_known_map_path,
    relative_action_order,
    wall_contact_decision,
)
from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState


_CARDINAL_ACTIONS = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)


class Edge(CutDFS):
    """CutDFS followed by circulation on the private known-FREE outer face.

    Flood the complement of known FREE space from a padded exterior: walls,
    unknown cells all admit water. Only observed FREE
    cells are walkable, including those labelled PRUNED by CutDFS. Trace the
    exterior face as a directed walk, not a set of boundary cells: narrow
    corridors and articulation cells may occur multiple times on that walk.
    Opposite hands traverse the same walk in opposite directions when their
    known outer contours agree. No true-map or other-agent data is used.
    Exploration and pruning remain inherited unchanged.
    """

    name = "edge"
    VERSION = "1.2"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._edge_active = False
        self._edge_target: Position | None = None
        self._edge_path: list[Position] = []
        self._edge_following = False
        self._edge_stalled = False
        self._edge_moves = 0
        self._edge_replans = 0
        self._edge_targets_rejected: set[Position] = set()
        self._edge_free_signature: frozenset[Position] | None = None
        self._edge_cycle: list[Position] = []
        self._edge_cycle_first: dict[Position, int] = {}
        self._edge_cycle_index: int | None = None
        self._edge_exterior: set[Position] = set()

    @property
    def is_complete(self) -> bool:
        # Perimeter circulation is intentionally ongoing. Completion is only
        # reported when the private map gives no safe, known edge route.
        return self._edge_stalled

    @staticmethod
    def _neighbors(position: Position):
        x, y = position
        for action in _CARDINAL_ACTIONS:
            dx, dy = ACTION_DELTAS[action]
            yield (x + dx, y + dy)

    def _choose_frontier_candidate(
        self, observation: AgentObservation, current: Position,
        candidates: list[tuple[Action, Position]],
    ) -> tuple[Action, Position]:
        """Re-align a newly encountered front wall onto the configured hand.

        Initial contact is handled by DFS. Later contact must use the same
        geometry instead of blindly taking the first DFS turn, which would
        put a front wall on the opposite side. Only eligible exploration
        candidates may be selected; reserved navigation is not intercepted.
        """
        _, alignment = wall_contact_decision(
            observation, self._heading, self.handedness
        )
        if alignment is not None:
            for candidate in candidates:
                if candidate[0] is alignment:
                    return candidate
        return super()._choose_frontier_candidate(observation, current, candidates)

    def _prepare_outer_cycle(self, observation: AgentObservation) -> None:
        """Cache one closed exterior-face walk of the reachable FREE graph.

        Coordinate bounds merely bound a private-map flood; they do not
        represent or assume the physical map dimensions. Four-connected water
        passes through walls and unknown space, stopping at observed FREE.
        The uppermost exposed interface seeds the unbounded graph face.
        L-F-R-B face traversal fills concave corners as well as thin branches;
        repeated *directed states*, rather than repeated cells, close the walk.
        """
        free = frozenset(cell.position for cell in observation.known_cells
                         if cell.state is CellState.FREE)
        if free == self._edge_free_signature:
            return
        self._edge_free_signature = free
        self._edge_cycle_index = None
        self._edge_cycle = []
        self._edge_cycle_first = {}
        self._edge_exterior = set()
        if observation.position not in free:
            return

        reachable = {observation.position}
        queue = deque(reachable)
        while queue:
            for neighbor in self._neighbors(queue.popleft()):
                if neighbor in free and neighbor not in reachable:
                    reachable.add(neighbor)
                    queue.append(neighbor)

        min_x = min(x for x, y in free) - 1
        max_x = max(x for x, y in free) + 1
        min_y = min(y for x, y in free) - 1
        max_y = max(y for x, y in free) + 1
        exterior = {(min_x, min_y)}
        queue = deque(exterior)
        while queue:
            for neighbor in self._neighbors(queue.popleft()):
                x, y = neighbor
                if (min_x <= x <= max_x and min_y <= y <= max_y
                        and neighbor not in free and neighbor not in exterior):
                    exterior.add(neighbor)
                    queue.append(neighbor)
        self._edge_exterior = exterior
        exposed = [p for p in reachable
                   if any(n in exterior for n in self._neighbors(p))]
        if not exposed:
            return
        start = min(exposed, key=lambda p: (p[1], p[0]))
        if len(reachable) == 1:
            self._edge_cycle = [start]
            self._edge_cycle_first = {start: 0}
            return

        # At the uppermost FREE cell the external water is above us. Facing
        # right puts it on our left. The reverse walk is the right-hand walk.
        current, heading = start, Action.RIGHT
        seen = {}
        states = []
        while (current, heading) not in seen:
            seen[current, heading] = len(states)
            states.append((current, heading))
            for action in relative_action_order(heading, "left"):
                dx, dy = ACTION_DELTAS[action]
                target = (current[0] + dx, current[1] + dy)
                if target in reachable:
                    current, heading = target, action
                    break
        cycle = [p for p, _ in states[seen[current, heading]:]]
        self._edge_cycle = cycle if self.handedness == "left" else cycle[::-1]
        for index, position in enumerate(self._edge_cycle):
            self._edge_cycle_first.setdefault(position, index)

    def _has_observed_outer_boundary(
        self, observation: AgentObservation, position: Position
    ) -> bool:
        """Compatibility helper: membership in the flood-derived outer walk."""
        self._prepare_outer_cycle(observation)
        return position in self._edge_cycle_first

    def _nearest_observed_edge_target(
        self, observation: AgentObservation, current: Position,
    ) -> tuple[Position, list[Position]] | None:
        """Shortest physical known-FREE approach, including pruned FREE cells."""
        self._prepare_outer_cycle(observation)
        perimeter = self._edge_cycle_first
        parent, _, order = known_map_bfs_tree(
            observation, current, self._heading, self.handedness
        )
        for target in order:
            if target not in perimeter:
                continue
            path = reconstruct_known_map_path(parent, target)
            if path:
                return target, path
        return None

    def _edge_action_from_current(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        self._prepare_outer_cycle(observation)
        cycle = self._edge_cycle
        if current not in self._edge_cycle_first:
            return None
        if len(cycle) == 1:
            return Action.WAIT
        index = self._edge_cycle_index
        if index is None or cycle[index] != current:
            index = self._edge_cycle_first[current]
        next_index = (index + 1) % len(cycle)
        target = cycle[next_index]
        # Recover safely if an external executor did not perform the last move.
        # The index is an occurrence in the contour, not just a cell coordinate.
        self._edge_cycle_index = next_index
        return action_between(current, target)

    def _advance_to_edge_target(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        """Follow the reserved shortest BFS route to the selected edge cell."""
        path = self._edge_path
        if current in path:
            path = path[path.index(current):]
        else:
            path = []

        if len(path) < 2 or observation.known_state(path[1]) is not CellState.FREE:
            self._edge_replans += 1
            planned = self._nearest_observed_edge_target(observation, current)
            if planned is None:
                self._edge_stalled = True
                return Action.WAIT
            self._edge_target, path = planned
            self._edge_path = path
            if len(path) < 2:
                self._edge_following = True
                return None

        self._edge_path = path
        action = action_between(current, path[1])
        self._heading = action
        self._edge_moves += 1
        return action

    def _activate_edge_fallback(
        self, observation: AgentObservation
    ) -> Action:
        self._edge_active = True
        current = observation.position
        planned = self._nearest_observed_edge_target(observation, current)
        if planned is None:
            # No reachable known-FREE contour is available.
            self._edge_stalled = True
            return Action.WAIT
        self._edge_target, self._edge_path = planned
        if len(self._edge_path) > 1:
            return self._advance_to_edge_target(observation, current) or Action.WAIT
        self._edge_following = True
        return Action.WAIT  # replaced by perimeter action in select_action

    def select_action(self, observation: AgentObservation) -> Action:
        self._physical_observation = observation
        if self._edge_stalled:
            return Action.WAIT

        current = observation.position
        if not self._edge_active:
            action = super().select_action(observation)
            if action is not Action.WAIT:
                return action
            activation_action = self._activate_edge_fallback(observation)
            if activation_action is not Action.WAIT:
                return activation_action
            if self._edge_stalled:
                return Action.WAIT

        if not self._edge_following:
            if current != self._edge_target:
                action = self._advance_to_edge_target(observation, current)
                if action is not None:
                    return action
            self._edge_following = True

        action = self._edge_action_from_current(observation, current)
        if action is not None:
            if action is not Action.WAIT:
                self._heading = action
                self._edge_moves += 1
            return action

        # New observations may change the outer contour. Rejoin it by BFS
        # if the current cell is no longer on the cached exterior walk.
        self._edge_targets_rejected.add(current)
        planned = self._nearest_observed_edge_target(observation, current)
        if planned is not None:
            target, path = planned
            if target != current and len(path) > 1:
                self._edge_target = target
                self._edge_path = path
                self._edge_following = False
                self._edge_replans += 1
                return self._advance_to_edge_target(observation, current) or Action.WAIT

        self._edge_stalled = True
        return Action.WAIT

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update(
            algorithm=self.name,
            version=self.VERSION,
            edge_base_policy="inherits_cut_dfs_backtracking_unchanged",
            edge_activation_policy="activate_only_after_inherited_cut_dfs_returns_wait",
            edge_active=self._edge_active,
            edge_target=self._edge_target,
            edge_following=self._edge_following,
            edge_stalled=self._edge_stalled,
            edge_moves=self._edge_moves,
            edge_replans=self._edge_replans,
            fallback_rule=(
                "bfs_to_nearest_reachable_exterior_face_cell;"
                "follow_closed_outer_face_walk_with_configured_handedness"
            ),
            perimeter_information_scope="private_known_free_graph_with_exterior_flood_through_walls_and_unknown",
            no_observed_boundary_behavior="use_exterior_flood_without_requiring_boundary_markers",
        )
        return config
