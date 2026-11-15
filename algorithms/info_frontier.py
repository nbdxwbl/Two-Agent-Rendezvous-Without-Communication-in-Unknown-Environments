"""Information-gain-per-cost frontier search for a stationary rendezvous target.

The policy uses only the agent's private known map. Every unvisited known-FREE
cell remains a possible location of the waiting agent; the score additionally
rewards cells whose visit is expected to reveal more UNKNOWN neighbors.
"""

from __future__ import annotations

from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState
from algorithms.base_algorithm import BaseAlgorithm
from algorithms.directional_search import (
    action_between,
    is_known_frontier,
    known_map_bfs_tree,
    normalize_heading,
    reconstruct_known_map_path,
)


class InformationGainFrontierPolicy(BaseAlgorithm):
    """Choose the unvisited known-FREE cell with best information per travel cost.

    For frontier cell ``v``:
        gain(v) = number of UNKNOWN orthogonal neighbors of v
        score(v) = gain(v) / (known-map shortest distance(v) + 1)

    UNKNOWN neighbors are counted as potential information gain, not assumed
    to be traversable. If no frontier remains, the policy falls back to the
    nearest unvisited known-FREE cell so a possible waiting-agent location is
    not silently omitted. Ties prefer larger gain, shorter distance, then the
    configured relative-direction BFS order.
    """

    name = "info"
    VERSION = "1.0"

    def __init__(
        self,
        handedness: str = "left",
        initial_heading: Action | str = Action.UP,
    ) -> None:
        if handedness not in {"left", "right"}:
            raise ValueError("handedness must be 'left' or 'right'")
        self.handedness = handedness
        self.initial_heading = normalize_heading(initial_heading)
        self.reset()

    def reset(self, seed: int | None = None) -> None:
        self._heading = self.initial_heading
        self._target: Position | None = None
        self._path: list[Position] | None = None
        self._path_version = -1
        self._complete = False
        self._targets_selected = 0
        self._targets_reached = 0
        self._navigation_steps = 0
        self._path_replans = 0
        self._last_gain = 0
        self._last_score = 0.0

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
            "search_structure": "known_map_frontiers_with_unvisited_cell_fallback",
            "frontier_selection": "information_gain_per_travel_cost",
            "gain_definition": "unknown_orthogonal_neighbors",
            "score_definition": "gain_divided_by_known_map_distance_plus_one",
            "navigation": "shortest_path_over_private_known_free_map",
            "targets_selected": self._targets_selected,
            "targets_reached": self._targets_reached,
            "navigation_steps": self._navigation_steps,
            "path_replans": self._path_replans,
            "last_target_gain": self._last_gain,
            "last_target_score": self._last_score,
            "information_scope": "private_known_map_only",
        }

    @staticmethod
    def _unknown_neighbor_count(
        observation: AgentObservation, position: Position
    ) -> int:
        x, y = position
        count = 0
        for neighbor in (
            (x, y - 1),
            (x + 1, y),
            (x, y + 1),
            (x - 1, y),
        ):
            state = observation.known_state(neighbor)
            if state is None or state is CellState.UNKNOWN:
                count += 1
        return count

    def _select_target(
        self, observation: AgentObservation
    ) -> tuple[Position, list[Position], int, float] | None:
        current = observation.position
        parent, distance, visit_order = known_map_bfs_tree(
            observation, current, self._heading, self.handedness
        )

        best: tuple[Position, list[Position], int, float] | None = None
        best_key: tuple[float, int, int, int] | None = None
        fallback: tuple[Position, list[Position]] | None = None
        for order_index, candidate in enumerate(visit_order):
            if candidate == current or observation.has_visited(candidate):
                continue
            if observation.known_state(candidate) is not CellState.FREE:
                continue

            if fallback is None:
                path = reconstruct_known_map_path(parent, candidate)
                if path is not None:
                    fallback = candidate, path

            if not is_known_frontier(observation, candidate):
                continue

            gain = self._unknown_neighbor_count(observation, candidate)
            if gain <= 0:
                continue
            candidate_distance = distance[candidate]
            score = gain / (candidate_distance + 1)
            # Higher utility, then more information, then shorter travel.
            key = (-score, -gain, candidate_distance, order_index)
            if best_key is None or key < best_key:
                path = reconstruct_known_map_path(parent, candidate)
                if path is None:
                    continue
                best_key = key
                best = candidate, path, gain, score
        if best is not None:
            return best
        if fallback is not None:
            candidate, path = fallback
            return candidate, path, 0, 0.0
        return None

    def _clear_target(self) -> None:
        self._target = None
        self._path = None
        self._path_version = -1

    def select_action(self, observation: AgentObservation) -> Action:
        if self._complete:
            return Action.WAIT

        current = observation.position
        if self._target is not None and observation.has_visited(self._target):
            self._targets_reached += 1
            self._clear_target()

        if self._target is None:
            selected = self._select_target(observation)
            if selected is None:
                self._complete = True
                return Action.WAIT
            self._target, self._path, self._last_gain, self._last_score = selected
            self._path_version = observation.known_map_version
            self._targets_selected += 1

        if self._path and len(self._path) > 1 and self._path[1] == current:
            self._path = self._path[1:]
        elif self._path and self._path[0] != current:
            self._path = None

        if (
            self._path is None
            or len(self._path) < 2
            or self._path_version != observation.known_map_version
        ):
            parent, _, _ = known_map_bfs_tree(
                observation, current, self._heading, self.handedness
            )
            self._path = reconstruct_known_map_path(parent, self._target)
            self._path_version = observation.known_map_version
            self._path_replans += 1

        if self._path is None or len(self._path) < 2:
            self._clear_target()
            selected = self._select_target(observation)
            if selected is None:
                self._complete = True
                return Action.WAIT
            self._target, self._path, self._last_gain, self._last_score = selected
            self._path_version = observation.known_map_version
            self._targets_selected += 1
            if len(self._path) < 2:
                self._clear_target()
                return Action.WAIT

        action = action_between(current, self._path[1])
        self._heading = action
        self._navigation_steps += 1
        return action
