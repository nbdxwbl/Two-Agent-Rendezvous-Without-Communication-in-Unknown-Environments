"""Cumulative-visibility pruning DFS with shortest known-map evacuation.

The original shortest-backtracking DFS is retained. Only the pruning layer is
changed: enclosed regions are detected from the cumulative observation
footprint, and PRUNED cells remain available to known-FREE BFS transit.
"""
from __future__ import annotations

from collections import deque
from typing import Any

from maps.base_map import Position
from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS
from algorithms.directional_search import (
    action_between,
    is_known_frontier,
    known_map_bfs_tree,
    reconstruct_known_map_path,
)
from simulation.records import Action, AgentObservation, CellState


class _PrunedObservationView:
    """Read-only observation proxy that exposes pruned cells as obstacles."""

    def __init__(self, observation: AgentObservation, pruned: set[Position]):
        self._observation = observation
        self._pruned = pruned

    def __getattr__(self, name: str) -> Any:
        return getattr(self._observation, name)

    def known_state(self, position: Position):
        if position in self._pruned:
            return CellState.OBSTACLE
        return self._observation.known_state(position)

    @property
    def known_free_cells(self):
        return tuple(
            position for position in self._observation.known_free_cells
            if position not in self._pruned
        )


class CutDFS(ShortestBacktrackingDFS):
    """Shortest-backtracking DFS with strict pruning and shortest evacuation."""

    name = "cut_dfs"
    VERSION = "1.2"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._pruned_cells: set[Position] = set()
        self._prune_events = 0
        self._prune_checks = 0
        self._last_scan_signature: tuple[int, int] | None = None
        self._last_pruned_region_size = 0
        self._total_pruned_region_cells = 0
        self._evacuation_path: list[Position] | None = None
        self._evacuation_target: Position | None = None
        self._evacuation_events = 0
        self._evacuation_moves = 0
        self._evacuation_replans = 0
        self._evacuation_active = False
        self._physical_observation: AgentObservation | None = None

    @staticmethod
    def _neighbors(position: Position):
        x, y = position
        yield x, y - 1
        yield x + 1, y
        yield x, y + 1
        yield x - 1, y

    def _shortest_path(
        self, known_free: set[Position], start: Position, goals: set[Position]
    ) -> list[Position] | None:
        if start not in known_free or not goals:
            return None
        queue: deque[Position] = deque([start])
        parent: dict[Position, Position | None] = {start: None}
        target = None
        while queue:
            current = queue.popleft()
            if current in goals:
                target = current
                break
            for neighbor in self._neighbors(current):
                if neighbor in parent or neighbor not in known_free:
                    continue
                parent[neighbor] = current
                queue.append(neighbor)
        if target is None:
            return None
        path = [target]
        while parent[path[-1]] is not None:
            path.append(parent[path[-1]])  # type: ignore[arg-type]
        path.reverse()
        return path

    def _prepare_evacuation(
        self, observation: AgentObservation, newly_pruned: set[Position]
    ) -> None:
        """Reserve a shortest route to the previous pending DFS branch point.

        This is part of the pruning transition only. The existing DFS/BFS
        implementations and their normal target policies remain unchanged.
        Routes are planned on the original known-FREE map, so known-FREE
        pruned cells may be used as transit shortcuts.
        """
        known_free = set(observation.known_free_cells)
        all_pruned = self._pruned_cells | newly_pruned
        exploration_view = _PrunedObservationView(observation, all_pruned)
        current = observation.position
        self._clear_route()
        self._evacuation_path = None
        self._evacuation_target = None
        self._evacuation_active = False

        # If the current cell itself is an unpruned DFS branch point, it is
        # already a valid return point. Do not walk away to another boundary
        # cell merely because it has a continuation outside the pruned pocket.
        if self._has_pending_known_branch(exploration_view, current):
            # No route is needed: the agent is already at a valid unpruned
            # branch point and can resume the original DFS from here.
            return

        # The previous pending ancestor is the last eligible node on the
        # current DFS stack. Keep the original stack ordering; BFS only chooses
        # the shortest route to that fixed destination.
        target = None
        for node in reversed(self._stack[:-1]):
            if node in all_pruned:
                continue
            if self._has_pending_known_branch(exploration_view, node):
                target = node
                break

        if target is not None:
            path = self._shortest_path(known_free, current, {target})
            if path and len(path) > 1:
                self._evacuation_path = path
                self._evacuation_target = target
                self._evacuation_active = True
                self._route_target = target
                self._route_kind = "stack"
                self._route_path = path
                self._route_map_version = observation.known_map_version
                self._evacuation_events += 1
                return

        # Preserve the original nearest unpruned-boundary exit as a fallback
        # when no pending DFS ancestor is currently known.
        outside = known_free - all_pruned
        if not outside:
            return
        boundary_cells = {
            cell for cell in outside
            if any(neighbor in newly_pruned for neighbor in self._neighbors(cell))
        }
        exits = {
            cell for cell in boundary_cells
            if any(
                neighbor in outside and neighbor not in boundary_cells
                for neighbor in self._neighbors(cell)
            )
        } or boundary_cells
        path = self._shortest_path(known_free, current, exits)
        if path and len(path) > 1:
            self._evacuation_path = path
            self._evacuation_target = path[-1]
            self._evacuation_active = True
            self._route_target = path[-1]
            self._route_kind = "branch"
            self._route_path = path
            self._route_map_version = observation.known_map_version
            self._evacuation_events += 1

    def _enclosed_components(
        self, observation: AgentObservation
    ) -> list[set[Position]]:
        """Find unvisited regions enclosed by the cumulative visibility field.

        ``known_cells`` is the union of all five-cell local observations so
        far. Two complementary cases are detected:

        1. Known-FREE but unvisited components whose complete boundary has
           already been observed.
        2. UNKNOWN pockets that cannot be reached from outside the observed
           footprint because known cells form a closed visual boundary.

        For both cases, a known-FREE cell must occur on the component boundary
        so the component is related to the agent's observed traversable area.
        An unknown gap remains open during the flood fill.
        """
        known = {cell.position: cell.state for cell in observation.known_cells}
        visible = {
            position for position, state in known.items()
            if state is not CellState.UNKNOWN
        }
        visited = set(observation.visited_cells)
        if not visible and not self._pruned_cells:
            return []

        components: list[set[Position]] = []

        # Case 1: observed FREE cells that have not been physically visited.
        candidates = {
            position
            for position, state in known.items()
            if state is CellState.FREE
            and position not in visited
            and position not in self._pruned_cells
        }
        unseen = set(candidates)
        while unseen:
            start = unseen.pop()
            component = {start}
            queue: deque[Position] = deque([start])
            while queue:
                current = queue.popleft()
                for neighbor in self._neighbors(current):
                    if neighbor in unseen:
                        unseen.remove(neighbor)
                        component.add(neighbor)
                        queue.append(neighbor)

            boundary_is_fully_visible = True
            touches_known_free_boundary = False
            for current in component:
                for neighbor in self._neighbors(current):
                    if neighbor in component:
                        continue
                    if neighbor not in visible:
                        boundary_is_fully_visible = False
                        break
                    neighbor_state = known.get(neighbor)
                    if neighbor_state is None or neighbor_state is CellState.UNKNOWN:
                        boundary_is_fully_visible = False
                        break
                    if neighbor_state is CellState.FREE:
                        touches_known_free_boundary = True
                    if (
                        neighbor_state is CellState.FREE
                        and neighbor not in visited
                        and neighbor not in self._pruned_cells
                    ):
                        # Defensive guard: this cell should have been absorbed
                        # into the same unvisited known-FREE component.
                        boundary_is_fully_visible = False
                        break
                if not boundary_is_fully_visible:
                    break

            if boundary_is_fully_visible and touches_known_free_boundary:
                components.append(component)

        # Case 2: UNKNOWN holes surrounded by the cumulative observed field.
        # All observed cells are barriers only for this topological test; they
        # remain physically traversable whenever their state is FREE.
        # Only genuinely observed cells may form a visual boundary. A PRUNED
        # label is an algorithmic decision, not a sensor observation, and must
        # never close a visibility gap.
        coordinates = set(visible)
        if coordinates:
            min_x = min(x for x, _ in coordinates) - 1
            max_x = max(x for x, _ in coordinates) + 1
            min_y = min(y for _, y in coordinates) - 1
            max_y = max(y for _, y in coordinates) + 1
            barriers = set(visible)

            def in_box(position: Position) -> bool:
                x, y = position
                return min_x <= x <= max_x and min_y <= y <= max_y

            outside: set[Position] = set()
            queue: deque[Position] = deque()
            for x in range(min_x, max_x + 1):
                for position in ((x, min_y), (x, max_y)):
                    if position not in barriers and position not in outside:
                        outside.add(position)
                        queue.append(position)
            for y in range(min_y + 1, max_y):
                for position in ((min_x, y), (max_x, y)):
                    if position not in barriers and position not in outside:
                        outside.add(position)
                        queue.append(position)

            while queue:
                current = queue.popleft()
                for neighbor in self._neighbors(current):
                    if (
                        not in_box(neighbor)
                        or neighbor in barriers
                        or neighbor in outside
                    ):
                        continue
                    outside.add(neighbor)
                    queue.append(neighbor)

            enclosed_unknown = {
                (x, y)
                for x in range(min_x + 1, max_x)
                for y in range(min_y + 1, max_y)
                if (x, y) not in barriers and (x, y) not in outside
            }
            unseen_unknown = set(enclosed_unknown)
            while unseen_unknown:
                start = unseen_unknown.pop()
                component = {start}
                component_queue: deque[Position] = deque([start])
                touches_known_free_boundary = False
                while component_queue:
                    current = component_queue.popleft()
                    for neighbor in self._neighbors(current):
                        if known.get(neighbor) is CellState.FREE:
                            touches_known_free_boundary = True
                        if neighbor in unseen_unknown:
                            unseen_unknown.remove(neighbor)
                            component.add(neighbor)
                            component_queue.append(neighbor)
                if touches_known_free_boundary:
                    # Absorb the adjacent known-FREE, never-visited fringe into
                    # the same pruned region. These cells were visible but are
                    # part of the enclosed pocket's interior, not useful DFS
                    # destinations. Their outside boundary must itself be
                    # observed or belong to this enclosed UNKNOWN component.
                    fringe_seeds = {
                        neighbor
                        for cell in component
                        for neighbor in self._neighbors(cell)
                        if known.get(neighbor) is CellState.FREE
                        and neighbor not in visited
                        and neighbor not in self._pruned_cells
                    }
                    fringe = set(fringe_seeds)
                    queue_fringe = deque(fringe_seeds)
                    while queue_fringe:
                        cell = queue_fringe.popleft()
                        for neighbor in self._neighbors(cell):
                            if (
                                known.get(neighbor) is CellState.FREE
                                and neighbor not in visited
                                and neighbor not in self._pruned_cells
                                and neighbor not in fringe
                            ):
                                fringe.add(neighbor)
                                queue_fringe.append(neighbor)
                    combined = component | fringe
                    # Include every FREE fringe cell whose own outside edge
                    # is already observed. Do not reject the whole connected
                    # fringe because one boundary cell still touches an
                    # unobserved exterior cell: that single leak cell remains
                    # explorable, while the enclosed interior cells are pruned.
                    safe_fringe: set[Position] = set()
                    for cell in fringe:
                        cell_boundary_closed = True
                        for neighbor in self._neighbors(cell):
                            if neighbor in combined:
                                continue
                            if neighbor not in visible and neighbor not in component:
                                cell_boundary_closed = False
                                break
                            if (
                                known.get(neighbor) is CellState.UNKNOWN
                                and neighbor not in component
                            ):
                                cell_boundary_closed = False
                                break
                        if cell_boundary_closed:
                            safe_fringe.add(cell)
                    components.append(component | safe_fringe)

        return components


    def _before_pruning(self, observation, newly_pruned):
        self._prepare_evacuation(observation, newly_pruned)

    def _update_pruning(self, observation: AgentObservation) -> bool:
        signature = (len(observation.trajectory), observation.known_map_version)
        if signature == self._last_scan_signature:
            return False
        self._last_scan_signature = signature
        self._prune_checks += 1

        newly_pruned: set[Position] = set()
        for component in self._enclosed_components(observation):
            newly_pruned.update(component - self._pruned_cells)
        if not newly_pruned:
            return False

        self._before_pruning(observation, newly_pruned)
        self._pruned_cells.update(newly_pruned)
        self._prune_events += 1
        self._last_pruned_region_size = len(newly_pruned)
        self._total_pruned_region_cells += len(newly_pruned)

        # Pruning removes exploration targets, not DFS history. Invalidate a
        # stale in-flight route/pending move, but keep the original stack and
        # parent map so the reserved evacuation can return to its branch point.
        self._pending = None
        return True

    def _advance_route(self, observation: AgentObservation) -> Action | None:
        """Navigate on the physical known-FREE graph, but validate targets
        against the exploration view. Thus PRUNED cells may be transit cells,
        never destinations.
        """
        raw = getattr(self, "_physical_observation", None) or observation
        target = self._route_target
        if target is None:
            return None
        if target in self._pruned_cells:
            self._clear_route()
            return None
        if self._route_kind == "frontier":
            view = _PrunedObservationView(raw, self._pruned_cells)
            if not is_known_frontier(view, target):
                self._clear_route()
                return None
        return super()._advance_route(raw)

    def _select_backtrack_action(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        """Keep the parent DFS target policy, while allowing BFS transit
        through known-FREE PRUNED cells. Only target eligibility is filtered.
        """
        raw = getattr(self, "_physical_observation", None) or observation
        parent, distance, visit_order = known_map_bfs_tree(
            raw, current, self._heading, self.handedness
        )

        stack_candidates: list[tuple[int, int, Position, int]] = []
        for index, node in enumerate(self._stack[:-1]):
            if node not in distance or node in self._pruned_cells:
                continue
            if not self._has_pending_known_branch(observation, node):
                continue
            stack_distance = len(self._stack) - 1 - index
            stack_candidates.append((distance[node], -index, node, stack_distance))

        if stack_candidates:
            _, negative_index, target, stack_distance = min(stack_candidates)
            path = reconstruct_known_map_path(parent, target)
            if path is not None and len(path) > 1:
                self._estimated_saved_moves += max(
                    0, stack_distance - (len(path) - 1)
                )
                self._start_route(target, "stack", path, raw)
                return self._advance_route(raw)

        for target in visit_order:
            if target == current or target in self._pruned_cells:
                continue
            if not is_known_frontier(observation, target):
                continue
            path = reconstruct_known_map_path(parent, target)
            if path is None or len(path) < 2:
                continue
            self._start_route(target, "frontier", path, raw)
            return self._advance_route(raw)

        return None

    def select_action(self, observation: AgentObservation) -> Action:
        self._physical_observation = observation
        # Reconcile the previous physical move before a pruning decision so
        # the active DFS stack includes the current cell and the last stack
        # entry is not mistakenly treated as an ancestor.
        current = observation.position
        self._initialize(current)
        self._reconcile_pending(current)
        self._update_pruning(observation)

        if self._evacuation_path:
            current = observation.position
            path = self._evacuation_path

            # Re-anchor if the simulator has advanced or the path was partially
            # consumed; never invent a move if the current cell is not on it.
            if path[0] != current:
                try:
                    path = path[path.index(current):]
                except ValueError:
                    self._evacuation_path = None
                    self._evacuation_target = None
                    self._evacuation_active = False
                    self._clear_route()
                    path = []

            if len(path) > 1:
                next_cell = path[1]
                # The reserved route may cross newly-pruned cells exactly once.
                if observation.known_state(next_cell) is CellState.FREE:
                    action = action_between(current, next_cell)
                    self._evacuation_path = path[1:]
                    self._evacuation_moves += 1
                    self._heading = action
                    return action

                self._evacuation_path = None
                self._evacuation_target = None
                self._evacuation_active = False
                self._clear_route()
                self._evacuation_replans += 1

            if self._evacuation_path and current == self._evacuation_target:
                self._evacuation_path = None
                self._evacuation_target = None
                self._evacuation_active = False

        return super().select_action(
            _PrunedObservationView(observation, self._pruned_cells)
        )

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update({
            "version": self.VERSION,
            "algorithm": self.name,
            "backtracking": "scheme_c_shortest_path",
            "region_pruning": "cumulative_visibility_enclosed_region_pruning",
            "region_detection": "flood_fill_over_cumulative_observation_footprint",
            "unknown_interior_policy": "treat_as_pruned_after_visibility_enclosure_proof",
            "pruned_cell_policy": "exclude_as_exploration_target_allow_known_free_bfs_transit",
            "current_branchpoint_policy": "continue_in_place_if_current_has_unpruned_pending_branch",
            "trajectory_boundary": "not_required_for_enclosure_detection",
            "pruned_cell_count": len(self._pruned_cells),
            "prune_events": self._prune_events,
            "prune_checks": self._prune_checks,
            "last_pruned_region_size": self._last_pruned_region_size,
            "total_pruned_region_cells": self._total_pruned_region_cells,
            "pruning_scope": "private_known_map_and_cumulative_visibility_only",
            "return_navigation": "known_free_bfs_including_pruned_transit",
            "post_pruning_evacuation": "shortest_bfs_to_nearest_pending_dfs_ancestor",
            "evacuation_active": self._evacuation_active,
            "evacuation_target": self._evacuation_target,
            "evacuation_events": self._evacuation_events,
            "evacuation_moves": self._evacuation_moves,
            "evacuation_replans": self._evacuation_replans,
        })
        return config
