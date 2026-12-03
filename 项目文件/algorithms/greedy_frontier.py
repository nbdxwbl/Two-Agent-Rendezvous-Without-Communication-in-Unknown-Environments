"""Greedy nearest-frontier exploration using only an agent's private map."""

from __future__ import annotations

from collections import deque

from maps.base_map import Position
from simulation.records import Action, AgentObservation
from algorithms.base_algorithm import BaseAlgorithm
from algorithms.directional_search import (
    action_between,
    PrivateKnownMapIndex,
    known_free_bfs_first_frontier,
    known_free_shortest_path,
    sample_initial_heading,
)


class GreedyFrontierExplorationPolicy(BaseAlgorithm):
    """Navigate to the nearest reachable known-FREE cell bordering unknown space.

    A target is retained until it is reached or ceases to be a frontier. The
    policy then recomputes the nearest frontier from the updated private map.
    Equal-distance choices use the configured left/right relative direction
    order. The policy never receives the true map or the other agent's state.
    """

    name = "greedy"
    VERSION = "1.0"

    def __init__(
        self,
        handedness: str = "left",
    ) -> None:
        if handedness not in {"left", "right"}:
            raise ValueError("handedness must be 'left' or 'right'")
        self.handedness = handedness
        self.reset()

    def reset(self, seed: int | None = None) -> None:
        self.initial_heading = sample_initial_heading(seed)
        self._heading = self.initial_heading
        self._target: Position | None = None
        self._path: deque[Position] | None = None
        self._path_version = -1
        self._resolved_frontiers: set[Position] = set()
        self._map_index = PrivateKnownMapIndex()
        self._complete = False
        self._targets_selected = 0
        self._targets_reached = 0
        self._navigation_steps = 0
        self._path_replans = 0

    @property
    def is_complete(self) -> bool:
        return self._complete

    @property
    def target(self) -> Position | None:
        return self._target

    def get_config(self) -> dict[str, object]:
        return {
            "version": self.VERSION,
            "handedness": self.handedness,
            "initial_heading": self.initial_heading.value,
            "search_structure": "known_map_frontier_set",
            "frontier_selection": "nearest_reachable_frontier",
            "frontier_definition": "known_free_cell_adjacent_to_unknown_cell",
            "navigation": "shortest_path_over_private_known_free_map",
            "tie_breaking": (
                "left_forward_right_back" if self.handedness == "left"
                else "right_forward_left_back"
            ),
            "targets_selected": self._targets_selected,
            "targets_reached": self._targets_reached,
            "navigation_steps": self._navigation_steps,
            "path_replans": self._path_replans,
            "information_scope": "private_known_map_only",
        }

    def _select_nearest_frontier(
        self, observation: AgentObservation
    ) -> tuple[Position, list[Position]] | None:
        current = observation.position
        index = self._map_index.update(observation)
        if not index.frontier_gain:
            return None
        path = known_free_bfs_first_frontier(
            index.free_cells,
            index.frontier_gain,
            current,
            self._heading,
            self.handedness,
            excluded=self._resolved_frontiers,
        )
        if path is None:
            return None
        return path[-1], path

    def _clear_target(self) -> None:
        self._target = None
        self._path = None
        self._path_version = -1

    def select_action(self, observation: AgentObservation) -> Action:
        if self._complete:
            return Action.WAIT

        current = observation.position
        index = self._map_index.update(observation)
        if self._target == current:
            self._targets_reached += 1
            self._resolved_frontiers.add(current)
            self._clear_target()
        elif self._target is not None and not index.is_frontier(self._target):
            self._clear_target()

        if self._target is None:
            selected = self._select_nearest_frontier(observation)
            if selected is None:
                self._complete = True
                return Action.WAIT
            self._target, path = selected
            self._path = deque(path)
            self._path_version = observation.known_map_version
            self._targets_selected += 1

        # Reuse the remaining route while the known map is unchanged. Shift
        # its origin after each successful move; replan only after new cells
        # are learned or the observed position no longer matches the route.
        if self._path and len(self._path) > 1 and self._path[1] == current:
            self._path.popleft()
        elif self._path and self._path[0] != current:
            self._path = None

        if (
            self._path is None
            or not self._path
            or self._path_version != observation.known_map_version
        ):
            path = known_free_shortest_path(
                index.free_cells,
                current,
                self._target,
                self._heading,
                self.handedness,
            )
            self._path_version = observation.known_map_version
            self._path = deque(path) if path is not None else None
            self._path_replans += 1

        if self._path is None or len(self._path) < 2:
            # Defensive recovery: a stale or inconsistent target must not
            # produce a WAIT loop while another reachable frontier exists.
            self._clear_target()
            selected = self._select_nearest_frontier(observation)
            if selected is None:
                self._complete = True
                return Action.WAIT
            self._target, path = selected
            self._path = deque(path)
            self._path_version = observation.known_map_version
            self._targets_selected += 1
            if len(self._path) < 2:
                self._clear_target()
                return Action.WAIT

        action = action_between(current, self._path[1])
        self._heading = action
        self._navigation_steps += 1
        return action
