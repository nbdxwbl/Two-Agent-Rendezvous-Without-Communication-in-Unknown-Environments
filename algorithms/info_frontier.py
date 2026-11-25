"""Information-gain-per-cost frontier search for a stationary rendezvous target.

The policy uses only the agent's private known map. Every unvisited known-FREE
cell remains a possible location of the waiting agent; the score additionally
rewards cells whose visit is expected to reveal more UNKNOWN neighbors.
"""

from __future__ import annotations

from collections import deque

from algorithms.base_algorithm import BaseAlgorithm
from algorithms.directional_search import (
    ACTION_DELTAS,
    PrivateKnownMapIndex,
    action_between,
    relative_action_order,
    known_free_shortest_path,
    sample_initial_heading,
    reconstruct_known_map_path,
)
from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState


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
    VERSION = "1.1"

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
        self._complete = False
        self._targets_selected = 0
        self._targets_reached = 0
        self._navigation_steps = 0
        self._path_replans = 0
        self._map_index = PrivateKnownMapIndex()
        self._last_gain = 0
        self._last_score = 0.0
        self._last_search_nodes = 0
        self._last_frontier_candidates = 0
        self._unvisited_frontiers: dict[Position, int] = {}
        self._unvisited_frontier_counts = [0, 0, 0, 0, 0]
        self._frontier_cache_version: int | None = None
        self._frontier_cache_step: int | None = None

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
            "frontier_search": "incremental_unvisited_frontiers_nearest_representative_per_gain",
            "gain_definition": "unknown_orthogonal_neighbors",
            "score_definition": "gain_divided_by_known_map_distance_plus_one",
            "navigation": "shortest_path_over_private_known_free_map",
            "targets_selected": self._targets_selected,
            "targets_reached": self._targets_reached,
            "navigation_steps": self._navigation_steps,
            "path_replans": self._path_replans,
            "last_target_gain": self._last_gain,
            "last_target_score": self._last_score,
            "last_search_nodes": self._last_search_nodes,
            "last_frontier_candidates": self._last_frontier_candidates,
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

    def _set_unvisited_frontier(self, position: Position, gain: int) -> None:
        """Update one entry in the private unvisited-Frontier index."""
        previous = self._unvisited_frontiers.get(position, 0)
        if previous == gain:
            return
        if previous:
            self._unvisited_frontier_counts[previous] -= 1
            self._unvisited_frontiers.pop(position, None)
        if gain:
            self._unvisited_frontiers[position] = gain
            self._unvisited_frontier_counts[gain] += 1

    def _rebuild_unvisited_frontiers(self, observation, index) -> None:
        """Rebuild the candidate index after initialization or a missed delta."""
        candidates = {
            position: gain
            for position, gain in index.frontier_gain.items()
            if not observation.has_visited(position)
        }
        counts = [0, 0, 0, 0, 0]
        for gain in candidates.values():
            if 0 < gain <= 4:
                counts[gain] += 1
        self._unvisited_frontiers = candidates
        self._unvisited_frontier_counts = counts

    def _ensure_index(self, observation: AgentObservation) -> PrivateKnownMapIndex:
        """Update the map index and unvisited Frontiers from a local delta.

        In the simulator, each decision adds at most the latest five-cell
        cross. Frontier status can only change at those cells and their four
        neighbors, so the unvisited candidate cache can be updated locally.
        If a step was skipped or the version delta is inconsistent, rebuild
        from the private observation to preserve correctness.
        """
        index = self._map_index
        step = int(getattr(observation, "step", 0))
        version = int(getattr(observation, "known_map_version", 0))
        if (
            self._frontier_cache_step == step
            and self._frontier_cache_version == version
        ):
            self._set_unvisited_frontier(observation.position, 0)
            return index

        previous_version = index._version
        previous_step = index._step
        latest = getattr(observation, "latest_observation", None)
        cells = getattr(latest, "cells", None)
        index.update(observation)

        can_apply_delta = (
            self._frontier_cache_step is not None
            and self._frontier_cache_version is not None
            and previous_version is not None
            and previous_step is not None
            and step == self._frontier_cache_step + 1
            and step == previous_step + 1
            and cells is not None
            and index._affected is not None
        )
        if not can_apply_delta:
            self._rebuild_unvisited_frontiers(observation, index)
        elif isinstance(observation, AgentObservation) and observation._visited_snapshot is not None:
            # On a simulator step only the current cell can become visited.
            # Other candidate changes are confined to the map index delta.
            for position in index._affected:
                gain = index.frontier_gain.get(position, 0)
                self._set_unvisited_frontier(
                    position, gain if gain and not observation.has_visited(position) else 0
                )
        else:
            affected: set[Position] = set()
            for cell in cells:
                position = tuple(cell.position)
                affected.add(position)
                affected.update(index._neighbors(position))
            for position in affected:
                gain = index.frontier_gain.get(position, 0)
                if gain and not observation.has_visited(position):
                    self._set_unvisited_frontier(position, gain)
                else:
                    self._set_unvisited_frontier(position, 0)

        self._frontier_cache_version = version
        self._frontier_cache_step = step
        self._set_unvisited_frontier(observation.position, 0)
        return index

    def _select_target(
        self, observation: AgentObservation
    ) -> tuple[Position, list[Position], int, float] | None:
        """Select the exact information-gain optimum with gain-class BFS.

        For a fixed gain g, score g/(distance+1) strictly decreases as
        distance increases. Therefore only the nearest unvisited Frontier of
        each gain value (1..4) can ever win. BFS discovers those nearest
        representatives in the original L-F-R-B / R-F-L-B order. Once a gain
        class has its first representative, all farther candidates in that
        class are dominated and need not be examined.

        A second admissible bound handles gain classes not found yet: after a
        complete distance layer d, their best possible score is at most
        max_unresolved_gain/(d+2). We stop only when the current best score is
        strictly greater than that bound. The strict float comparison mirrors
        the original score comparison, including its rounding and tie rules.

        If there are no unvisited Frontier candidates, the first unvisited
        FREE cell dequeued by BFS is the exact original fallback target.
        """
        current = observation.position
        index = self._ensure_index(observation)
        free_cells = index.free_cells
        if current not in free_cells:
            self._last_search_nodes = 0
            self._last_frontier_candidates = 0
            return None

        deltas = tuple(
            ACTION_DELTAS[action]
            for action in relative_action_order(self._heading, self.handedness)
        )

        # Only unvisited Frontier cells can win. There are at most four score
        # classes regardless of the number of frontier positions.
        frontier_targets = self._unvisited_frontiers
        unresolved_gains = {
            gain for gain in range(1, 5)
            if self._unvisited_frontier_counts[gain] > 0
        }
        self._last_frontier_candidates = len(frontier_targets)
        if (not frontier_targets and getattr(observation, "_static_terrain", False)
                and len(free_cells) == observation.visited_cell_count):
            # Every known FREE cell is connected to an observed center.
            # The reference BFS would exhaust this entire visited component.
            self._last_search_nodes = len(free_cells)
            return None

        queue = deque([current])
        parent: dict[Position, Position | None] = {current: None}
        fallback: Position | None = None
        best_candidate: Position | None = None
        best_gain = 0
        best_score = 0.0
        best_distance: int | None = None
        best_key: tuple[float, int, int] | None = None
        self._last_search_nodes = 0
        distance = 0
        layer_remaining = 1
        next_layer_count = 0

        while queue:
            candidate = queue.popleft()
            layer_remaining -= 1
            self._last_search_nodes += 1

            if candidate != current:
                if fallback is None and not observation.has_visited(candidate):
                    fallback = candidate

                gain = frontier_targets.get(candidate, 0)
                if gain in unresolved_gains:
                    # This is the nearest candidate of this gain class; BFS
                    # queue order resolves equal-distance ties exactly.
                    unresolved_gains.remove(gain)
                    score = gain / (distance + 1)
                    key = (-score, -gain, distance)
                    if best_key is None or key < best_key:
                        best_key = key
                        best_candidate = candidate
                        best_gain = gain
                        best_score = score
                        best_distance = distance

            x, y = candidate
            for dx, dy in deltas:
                neighbor = (x + dx, y + dy)
                if neighbor in parent or neighbor not in free_cells:
                    continue
                parent[neighbor] = candidate
                queue.append(neighbor)
                next_layer_count += 1

            if layer_remaining == 0:
                # The whole current distance layer has been processed. Any
                # unresolved gain class must have distance >= distance + 1.
                if best_candidate is not None:
                    if not unresolved_gains:
                        break
                    max_unresolved_gain = max(unresolved_gains)
                    assert best_distance is not None
                    upper_bound = max_unresolved_gain / (distance + 2)
                    if best_score > upper_bound:
                        break

                distance += 1
                layer_remaining = next_layer_count
                next_layer_count = 0

            # With no Frontier candidate at all, the first unvisited FREE node
            # is the exact fallback winner; no additional BFS work is needed.
            if not unresolved_gains and best_candidate is None and fallback is not None:
                break

        selected = best_candidate if best_candidate is not None else fallback
        if selected is None:
            return None
        path = reconstruct_known_map_path(parent, selected)
        if path is None:
            return None
        if best_candidate is None:
            return selected, path, 0, 0.0
        return selected, path, best_gain, best_score

    def _clear_target(self) -> None:
        self._target = None
        self._path = None
        self._path_version = -1

    def select_action(self, observation: AgentObservation) -> Action:
        if self._complete:
            return Action.WAIT

        current = observation.position
        index = self._ensure_index(observation)
        if self._target is not None and observation.has_visited(self._target):
            self._targets_reached += 1
            self._clear_target()

        if self._target is None:
            selected = self._select_target(observation)
            if selected is None:
                self._complete = True
                return Action.WAIT
            self._target, path, self._last_gain, self._last_score = selected
            self._path = deque(path)
            self._path_version = observation.known_map_version
            self._targets_selected += 1

        if self._path and len(self._path) > 1 and self._path[1] == current:
            self._path.popleft()
        elif self._path and self._path[0] != current:
            self._path = None

        if (
            self._path is None
            or len(self._path) < 2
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
            self._clear_target()
            selected = self._select_target(observation)
            if selected is None:
                self._complete = True
                return Action.WAIT
            self._target, path, self._last_gain, self._last_score = selected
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
