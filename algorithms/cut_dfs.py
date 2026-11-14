"""Go-style zero-liberty pruning DFS with shortest known-map evacuation.

The original shortest-backtracking DFS is retained. The pruning layer uses a
single exterior flood-fill over the cumulative observation footprint: cells
that cannot connect to the unobserved exterior are captured, together with
known-FREE unvisited fringe cells that have no exterior unknown neighbor.
PRUNED is an exploration label, not a physical obstacle; known-FREE PRUNED
cells remain available to BFS transit.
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
    """Exploration view that hides PRUNED targets without falsifying FREE cells.

    A PRUNED known-FREE cell keeps its physical state and remains traversable
    by navigation. ``has_visited`` is widened only for exploration selection,
    so the ordinary DFS does not choose it as a new branch. Unknown PRUNED
    cells are hidden from frontier detection because they are no longer valid
    exploration targets.
    """

    def __init__(self, observation: AgentObservation, pruned: set[Position]):
        self._observation = observation
        self._pruned = pruned

    def __getattr__(self, name: str) -> Any:
        return getattr(self._observation, name)

    def known_state(self, position: Position):
        # Always preserve the physical state. Pruning is exposed separately so
        # wall sensing never mistakes a virtual pruning label for a real wall.
        return self._observation.known_state(position)

    def has_visited(self, position: Position) -> bool:
        return position in self._pruned or self._observation.has_visited(position)

    def is_pruned(self, position: Position) -> bool:
        return position in self._pruned

    @property
    def known_free_cells(self):
        return tuple(
            position for position in self._observation.known_free_cells
            if position not in self._pruned
        )


class CutDFS(ShortestBacktrackingDFS):
    """Shortest-backtracking DFS with strict pruning and shortest evacuation."""

    name = "cut_dfs"
    VERSION = "1.3"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._pruned_cells: set[Position] = set()
        self._prune_events = 0
        self._prune_checks = 0
        self._last_scan_signature: tuple[int, int] | None = None
        self._last_pruned_region_size = 0
        self._total_pruned_region_cells = 0
        self._last_pruned_unknown_count = 0
        self._last_pruned_known_free_count = 0
        self._total_pruned_unknown_count = 0
        self._total_pruned_known_free_count = 0
        self._last_zero_liberty_component_count = 0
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
        """Return Go-style captured regions using one exterior flood fill.

        The cumulative observed footprint is the enclosing boundary for this
        topological test. Every genuinely observed cell (FREE or OBSTACLE) blocks the exterior flood; an algorithmic PRUNED label never
        creates a boundary by itself.

        1. Flood from a one-cell padded box around the observed footprint
           through every non-visible cell. These cells are the outside-connected
           unknown space (the remaining liberties).
        2. Non-visible cells inside the box that the flood cannot reach are
           zero-liberty UNKNOWN territory and are captured.
        3. Add known-FREE, unvisited cells whose four neighbors are all either
           genuinely visible or inside the captured UNKNOWN territory. These
           are the known-FREE interior fringe: they cannot expose an outside
           unknown cell and therefore have no remaining exploration value.
        4. Return connected components of the union. This single captured mask
           replaces separate trajectory-loop and route-plus-obstacle tests.

        Four-neighbor connectivity is used throughout, matching the simulator's
        legal movement graph. Missing cells and UNKNOWN cells connected to the
        padded exterior remain liberties and prevent capture.
        """
        known = {cell.position: cell.state for cell in observation.known_cells}
        visible = {
            position
            for position, state in known.items()
            if state is not CellState.UNKNOWN
        }
        if not visible:
            return []

        visited = set(observation.visited_cells)
        min_x = min(x for x, _ in visible) - 1
        max_x = max(x for x, _ in visible) + 1
        min_y = min(y for _, y in visible) - 1
        max_y = max(y for _, y in visible) + 1

        # A flat byte mask avoids allocating/hash-checking coordinate tuples
        # for every flood edge. 0=unseen, 1=observed, 2=exterior. The padded
        # frame is entirely exterior, so row-wrap neighbors cannot leak into
        # the interior. Connectivity and the captured mask are unchanged.
        width = max_x - min_x + 1
        height = max_y - min_y + 1
        size = width * height
        mask = bytearray(size)
        for x, y in visible:
            mask[(y - min_y) * width + x - min_x] = 1
        queue = deque()
        for x in range(width):
            queue.append(x)
            queue.append(size - width + x)
        for y in range(1, height - 1):
            queue.append(y * width)
            queue.append(y * width + width - 1)
        for index in queue:
            mask[index] = 2
        while queue:
            index = queue.popleft()
            for neighbor in (index - width, index + 1, index + width, index - 1):
                if 0 <= neighbor < size and mask[neighbor] == 0:
                    mask[neighbor] = 2
                    queue.append(neighbor)

        enclosed_unknown = {
            (x, y)
            for x in range(min_x + 1, max_x)
            for y in range(min_y + 1, max_y)
            if mask[(y - min_y) * width + x - min_x] == 0
        }

        # Merge the known-FREE interior fringe into the same captured mask.
        # A FREE cell is safe to prune only if it has no adjacent unknown
        # position connected to the exterior (or outside the observed box).
        known_free_unvisited = {
            position
            for position, state in known.items()
            if state is CellState.FREE
            and position not in visited
            and position not in self._pruned_cells
        }
        captured_free: set[Position] = set()
        for position in known_free_unvisited:
            if all(
                neighbor in visible or neighbor in enclosed_unknown
                for neighbor in self._neighbors(position)
            ):
                captured_free.add(position)

        captured = (enclosed_unknown | captured_free) - self._pruned_cells
        if not captured:
            return []

        # One component extraction over the unified captured mask. Sorting
        # seeds makes diagnostics and tests deterministic without changing
        # which cells are captured.
        components: list[set[Position]] = []
        unseen = set(captured)
        while unseen:
            start = min(unseen)
            unseen.remove(start)
            component = {start}
            component_queue: deque[Position] = deque([start])
            while component_queue:
                current = component_queue.popleft()
                for neighbor in self._neighbors(current):
                    if neighbor in unseen:
                        unseen.remove(neighbor)
                        component.add(neighbor)
                        component_queue.append(neighbor)
            components.append(component)

        return components


    def _before_pruning(self, observation, newly_pruned):
        self._prepare_evacuation(observation, newly_pruned)

    def _update_pruning(self, observation: AgentObservation) -> bool:
        # Pruning depends on newly observed cells and newly visited FREE cells,
        # not on the order or shape of the physical trajectory.
        # Lightweight observation doubles may not expose the count property.
        count = getattr(observation, "visited_cell_count", None)
        if count is None:
            count = len(observation.visited_cells)
        signature = (count, observation.known_map_version)
        if signature == self._last_scan_signature:
            return False
        self._last_scan_signature = signature
        self._prune_checks += 1

        components = self._enclosed_components(observation)
        self._last_zero_liberty_component_count = len(components)
        newly_pruned: set[Position] = set()
        for component in components:
            newly_pruned.update(component)
        newly_pruned.difference_update(self._pruned_cells)
        if not newly_pruned:
            return False

        # One classification pass, without rebuilding the entire known map.
        unknown_count = 0
        known_free_count = 0
        for position in newly_pruned:
            state = observation.known_state(position)
            if state is None or state is CellState.UNKNOWN:
                unknown_count += 1
            elif state is CellState.FREE:
                known_free_count += 1

        self._before_pruning(observation, newly_pruned)
        self._pruned_cells.update(newly_pruned)
        self._prune_events += 1
        self._last_pruned_region_size = len(newly_pruned)
        self._total_pruned_region_cells += len(newly_pruned)
        self._last_pruned_unknown_count = unknown_count
        self._last_pruned_known_free_count = known_free_count
        self._total_pruned_unknown_count += unknown_count
        self._total_pruned_known_free_count += known_free_count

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
            "region_pruning": "go_style_zero_liberty_pruning",
            "region_detection": "single_exterior_flood_fill_over_cumulative_observation_footprint",
            "go_liberty_rule": "capture_non_visible_cells_not_reachable_from_padded_exterior",
            "known_free_fringe_rule": "capture_unvisited_known_free_cells_without_exterior_unknown_neighbors",
            "pruning_boundary": "cumulative_observed_footprint_free_and_obstacle",
            "trajectory_boundary": "not_used_for_enclosure_detection",
            "legacy_route_loop_detection": "removed_unified_into_go_style_flood_fill",
            "legacy_route_obstacle_loop_detection": "removed_unified_into_go_style_flood_fill",
            "pruned_cell_policy": "exclude_as_exploration_target_allow_known_free_bfs_transit",
            "current_branchpoint_policy": "continue_in_place_if_current_has_unpruned_pending_branch",
            "pruned_cell_count": len(self._pruned_cells),
            "prune_events": self._prune_events,
            "prune_checks": self._prune_checks,
            "last_pruned_region_size": self._last_pruned_region_size,
            "total_pruned_region_cells": self._total_pruned_region_cells,
            "last_zero_liberty_component_count": self._last_zero_liberty_component_count,
            "last_pruned_unknown_count": self._last_pruned_unknown_count,
            "last_pruned_known_free_count": self._last_pruned_known_free_count,
            "total_pruned_unknown_count": self._total_pruned_unknown_count,
            "total_pruned_known_free_count": self._total_pruned_known_free_count,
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
