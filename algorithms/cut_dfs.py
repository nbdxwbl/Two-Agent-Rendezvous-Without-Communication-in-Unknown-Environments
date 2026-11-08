"""Shortest-backtracking left/right DFS with strict enclosed-region pruning.

The policy treats its own traversed cells as virtual barriers for its private
planner. Known physical obstacles/boundaries are also barriers. Any remaining
4-connected component that cannot be flood-filled from the outside of the
currently known bounding box, and that touches the agent's trajectory, is
strictly pruned. The trajectory boundary itself remains traversable.
"""
from __future__ import annotations

from collections import deque
from typing import Any

from maps.base_map import Position
from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS
from simulation.records import AgentObservation, CellState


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
    """Scheme-C DFS plus strict pruning of trajectory-enclosed regions.

    The algorithm retains the shortest-backtracking DFS behavior and adds a
    private virtual-obstacle layer. Pruned cells are never reactivated during
    the run. Cells on the trajectory boundary are not pruned, so the agent can
    continue moving along that boundary and explore the exterior.
    """

    name = "cut_dfs"
    VERSION = "1.0"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._pruned_cells: set[Position] = set()
        self._prune_events = 0
        self._prune_checks = 0
        self._last_scan_signature: tuple[int, int] | None = None
        self._last_pruned_region_size = 0
        self._total_pruned_region_cells = 0

    @staticmethod
    def _neighbors(position: Position):
        x, y = position
        yield x, y - 1
        yield x + 1, y
        yield x, y + 1
        yield x - 1, y

    def _enclosed_components(
        self, observation: AgentObservation
    ) -> list[set[Position]]:
        known = {cell.position: cell.state for cell in observation.known_cells}
        trajectory = set(observation.trajectory)
        if not trajectory:
            return []

        barriers = set(trajectory)
        barriers.update(
            position for position, state in known.items()
            if state in {CellState.OBSTACLE, CellState.BOUNDARY}
        )
        coordinates = set(known) | trajectory
        min_x = min(x for x, _ in coordinates) - 1
        max_x = max(x for x, _ in coordinates) + 1
        min_y = min(y for _, y in coordinates) - 1
        max_y = max(y for _, y in coordinates) + 1

        def in_box(position: Position) -> bool:
            x, y = position
            return min_x <= x <= max_x and min_y <= y <= max_y

        # Unknown cells are treated as potentially traversable during the
        # flood fill. Thus a pocket is pruned only when known walls/boundaries
        # plus the agent's own trajectory actually disconnect it from outside.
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
                if not in_box(neighbor) or neighbor in barriers or neighbor in outside:
                    continue
                outside.add(neighbor)
                queue.append(neighbor)

        enclosed = {
            (x, y)
            for x in range(min_x + 1, max_x)
            for y in range(min_y + 1, max_y)
            if (x, y) not in barriers and (x, y) not in outside
        }
        if not enclosed:
            return []

        # Keep only enclosed components whose boundary includes at least one
        # trajectory cell. A pocket bounded solely by known physical walls is
        # not a region created by this agent's route and is left unchanged.
        components: list[set[Position]] = []
        unseen = set(enclosed)
        while unseen:
            start = unseen.pop()
            component = {start}
            component_queue = deque([start])
            touches_trajectory = False
            while component_queue:
                current = component_queue.popleft()
                for neighbor in self._neighbors(current):
                    if neighbor in trajectory:
                        touches_trajectory = True
                    if neighbor in unseen:
                        unseen.remove(neighbor)
                        component.add(neighbor)
                        component_queue.append(neighbor)
            if touches_trajectory:
                components.append(component)
        return components

    def _before_pruning(self, observation, newly_pruned):
        pass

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

        # A route or active DFS stack may point into the newly pruned pocket.
        # Re-root at the current boundary cell; preserve all discovered history.
        current = observation.position
        self._clear_route()
        self._pending = None
        self._stack = [current]
        self._parent[current] = None
        self._discovered.add(current)
        self._approach_seen.add(current)
        return True

    def select_action(self, observation: AgentObservation):
        self._update_pruning(observation)
        return super().select_action(
            _PrunedObservationView(observation, self._pruned_cells)
        )

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update({
            "version": self.VERSION,
            "algorithm": self.name,
            "backtracking": "scheme_c_shortest_path",
            "region_pruning": "strict_enclosed_component_pruning",
            "region_detection": "flood_fill_with_known_obstacles_and_own_trajectory_barriers",
            "unknown_interior_policy": "treat_as_pruned_after_enclosure_proof",
            "trajectory_boundary": "kept_traversable",
            "pruned_cell_count": len(self._pruned_cells),
            "prune_events": self._prune_events,
            "prune_checks": self._prune_checks,
            "last_pruned_region_size": self._last_pruned_region_size,
            "total_pruned_region_cells": self._total_pruned_region_cells,
            "pruning_scope": "private_agent_map_and_own_trajectory_only",
        })
        return config
