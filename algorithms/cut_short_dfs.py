"""Strict enclosed-region pruning DFS with shortest known-map evacuation.

The policy inherits cut_dfs pruning and shortest-backtracking behavior. When a
new pocket is detected, it computes a shortest route on the agent's pre-prune
known-FREE map to the nearest reachable unpruned boundary cell. That one-time
evacuation route is followed before normal cut/short-DFS decisions resume.
No true-map or other-agent state is accessed.
"""
from __future__ import annotations

from collections import deque

from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState
from algorithms.cut_dfs import CutDFS
from algorithms.directional_search import ACTION_DELTAS, action_between


class CutShortDFS(CutDFS):
    """Independent cut + shortest-exit policy; does not modify CutDFS."""

    name = "cut_short_dfs"
    VERSION = "1.1"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._evacuation_path: list[Position] | None = None
        self._evacuation_target: Position | None = None
        self._evacuation_events = 0
        self._evacuation_moves = 0
        self._evacuation_replans = 0

    @staticmethod
    def _neighbors(position: Position):
        x, y = position
        for action in (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT):
            dx, dy = ACTION_DELTAS[action]
            yield (x + dx, y + dy)

    def _shortest_path(
        self, known_free: set[Position], start: Position, goals: set[Position]
    ) -> list[Position] | None:
        if start not in known_free or not goals:
            return None
        queue = deque([start])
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
        """Find the nearest known-free exit cell on the unpruned side.

        The route is calculated before the parent class applies the virtual
        obstacles, so it may cross the newly-pruned pocket once. Its endpoint
        must be outside the new pocket and adjacent to known-free exterior.
        """
        known_free = set(observation.known_free_cells) - self._pruned_cells
        outside = known_free - newly_pruned
        if not outside:
            return

        # Candidate exits are unpruned cells adjacent to the newly-pruned
        # component. The BFS tie-break is deterministic (UP, RIGHT, DOWN, LEFT).
        boundary_cells = {
            cell for cell in outside
            if any(neighbor in newly_pruned for neighbor in self._neighbors(cell))
        }
        # Prefer an exit cell that has a known-FREE continuation away from
        # the pocket. This makes the evacuation leave the enclosed area rather
        # than stop immediately at its rim.
        exits = {
            cell for cell in boundary_cells
            if any(
                neighbor in outside and neighbor not in boundary_cells
                for neighbor in self._neighbors(cell)
            )
        } or boundary_cells
        if not exits:
            return

        path = self._shortest_path(known_free, observation.position, exits)
        if path and len(path) > 1:
            self._evacuation_path = path
            self._evacuation_target = path[-1]
            self._evacuation_events += 1

    def _before_pruning(self, observation, newly_pruned):
        self._prepare_evacuation(observation, newly_pruned)

    def select_action(self, observation: AgentObservation) -> Action:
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
                    path = []

            if len(path) > 1:
                next_cell = path[1]
                # Use the real private observation here: the reserved route is
                # allowed to cross newly-pruned cells exactly once.
                if observation.known_state(next_cell) is CellState.FREE:
                    action = action_between(current, next_cell)
                    self._evacuation_path = path[1:]
                    self._evacuation_moves += 1
                    self._heading = action
                    return action

                self._evacuation_path = None
                self._evacuation_target = None
                self._evacuation_replans += 1

            if self._evacuation_path and current == self._evacuation_target:
                self._evacuation_path = None
                self._evacuation_target = None

        # CutDFS.select_action invokes pruning again (idempotent), then delegates
        # to ShortestBacktrackingDFS with the pruned private observation view.
        return super().select_action(observation)

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update({
            "algorithm": self.name,
            "version": self.VERSION,
            "post_pruning_evacuation": "shortest_known_free_path_to_unpruned_exit",
            "evacuation_events": self._evacuation_events,
            "evacuation_moves": self._evacuation_moves,
            "evacuation_replans": self._evacuation_replans,
        })
        return config
