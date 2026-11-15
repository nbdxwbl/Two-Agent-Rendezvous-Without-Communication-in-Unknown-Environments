"""Short-horizon minimum-latency frontier search for a stationary target.

The policy uses a bounded beam search to choose a short sequence of reachable
frontiers. It minimizes the sum of predicted first-arrival times of frontier
cells, counting any frontier crossed en route as reached. All routes are
computed on the agent's private known-FREE map only.
"""

from __future__ import annotations

from dataclasses import dataclass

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


@dataclass(frozen=True)
class _BeamState:
    endpoint: Position
    heading: Action
    elapsed: int
    first_target: Position
    covered: frozenset[Position]
    first_times: tuple[tuple[Position, int], ...]
    sequence: tuple[Position, ...]


class LatencyFrontierPolicy(BaseAlgorithm):
    """Plan a short frontier visit sequence with a truncated latency objective.

    At each target-selection event, collect reachable unvisited frontiers and
    retain the nearest ``candidate_limit``. A beam search considers up to
    ``lookahead`` frontier destinations. For a candidate route, each frontier
    first encountered along a path receives its predicted arrival time. Any
    remaining candidate frontier is assigned the plan's ending time. The
    resulting sum is a finite-horizon approximation of minimum latency.

    If no frontier remains but known-FREE cells have not yet been visited, the
    policy searches those cells as a final safety net. It never prunes cells,
    reads the true map, or accesses the other agent's state.
    """

    name = "lat"
    VERSION = "1.0"

    def __init__(
        self,
        handedness: str = "left",
        initial_heading: Action | str = Action.UP,
        *,
        lookahead: int = 3,
        beam_width: int = 16,
        candidate_limit: int = 12,
    ) -> None:
        if handedness not in {"left", "right"}:
            raise ValueError("handedness must be 'left' or 'right'")
        if lookahead < 1 or beam_width < 1 or candidate_limit < 1:
            raise ValueError("lookahead, beam_width, and candidate_limit must be positive")
        self.handedness = handedness
        self.initial_heading = normalize_heading(initial_heading)
        self.lookahead = int(lookahead)
        self.beam_width = int(beam_width)
        self.candidate_limit = int(candidate_limit)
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
        self._plans_computed = 0
        self._last_plan_latency = 0
        self._last_plan_targets = 0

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
            "search_structure": "bounded_frontier_route_beam_search",
            "objective": "sum_of_predicted_first_arrival_times",
            "lookahead": self.lookahead,
            "beam_width": self.beam_width,
            "candidate_limit": self.candidate_limit,
            "fallback": "nearest_unvisited_known_free_cell_when_no_frontier_exists",
            "navigation": "shortest_path_over_private_known_free_map",
            "targets_selected": self._targets_selected,
            "targets_reached": self._targets_reached,
            "navigation_steps": self._navigation_steps,
            "path_replans": self._path_replans,
            "plans_computed": self._plans_computed,
            "last_plan_latency": self._last_plan_latency,
            "last_plan_covered_targets": self._last_plan_targets,
            "information_scope": "private_known_map_only",
        }

    def _candidate_targets(
        self,
        observation: AgentObservation,
        visit_order: tuple[Position, ...],
    ) -> list[Position]:
        frontiers = [
            position
            for position in visit_order
            if position != observation.position
            and observation.known_state(position) is CellState.FREE
            and not observation.has_visited(position)
            and is_known_frontier(observation, position)
        ]
        if frontiers:
            return frontiers[: self.candidate_limit]

        # A cell can be a possible rendezvous location even if all its
        # neighbors have already been observed. Do not silently omit it.
        remaining = [
            position
            for position in visit_order
            if position != observation.position
            and observation.known_state(position) is CellState.FREE
            and not observation.has_visited(position)
        ]
        return remaining[: self.candidate_limit]

    @staticmethod
    def _latency_score(
        state: _BeamState, candidate_count: int, horizon: int | None = None
    ) -> int:
        first_times = dict(state.first_times)
        uncovered = candidate_count - len(first_times)
        cutoff = state.elapsed if horizon is None else horizon
        return sum(first_times.values()) + uncovered * cutoff

    def _select_first_target(
        self, observation: AgentObservation
    ) -> tuple[Position, int, int] | None:
        current = observation.position
        root_parent, root_distance, root_order = known_map_bfs_tree(
            observation, current, self._heading, self.handedness
        )
        candidates = self._candidate_targets(observation, root_order)
        if not candidates:
            return None

        candidate_set = set(candidates)
        candidate_rank = {position: index for index, position in enumerate(candidates)}
        distance_cache: dict[
            tuple[Position, Action],
            tuple[dict[Position, Position | None], dict[Position, int]],
        ] = {
            (current, self._heading): (root_parent, root_distance)
        }

        def tree_from(
            start: Position, heading: Action
        ) -> tuple[dict[Position, Position | None], dict[Position, int]]:
            key = (start, heading)
            cached = distance_cache.get(key)
            if cached is None:
                parent, distance, _ = known_map_bfs_tree(
                    observation, start, heading, self.handedness
                )
                cached = (parent, distance)
                distance_cache[key] = cached
            return cached

        initial = _BeamState(
            endpoint=current,
            heading=self._heading,
            elapsed=0,
            first_target=(-1, -1),
            covered=frozenset(),
            first_times=(),
            sequence=(),
        )
        beam = [initial]
        max_depth = min(self.lookahead, len(candidates))

        for _depth in range(max_depth):
            expanded: list[_BeamState] = []
            for state in beam:
                if len(state.covered) == len(candidates):
                    # Keep a completed route in the beam while other routes
                    # use the remaining lookahead depth.
                    expanded.append(state)
                    continue
                parent, _ = tree_from(state.endpoint, state.heading)
                for candidate in candidates:
                    if candidate in state.covered:
                        continue
                    path = reconstruct_known_map_path(parent, candidate)
                    if path is None or len(path) < 2:
                        continue

                    new_elapsed = state.elapsed + len(path) - 1
                    new_covered = set(state.covered)
                    new_first_times = dict(state.first_times)
                    for path_index, position in enumerate(path[1:], start=1):
                        if position in candidate_set and position not in new_covered:
                            new_covered.add(position)
                            new_first_times[position] = state.elapsed + path_index

                    new_heading = action_between(path[-2], path[-1])
                    first_target = (
                        candidate if not state.sequence else state.first_target
                    )
                    expanded.append(
                        _BeamState(
                            endpoint=candidate,
                            heading=new_heading,
                            elapsed=new_elapsed,
                            first_target=first_target,
                            covered=frozenset(new_covered),
                            first_times=tuple(sorted(new_first_times.items())),
                            sequence=state.sequence + (candidate,),
                        )
                    )

            if not expanded:
                break

            # Compare plans at a common time cutoff. Otherwise a short partial
            # plan would look artificially good simply because its clock has
            # not advanced as far as a longer route.
            horizon = max(state.elapsed for state in expanded)

            expanded.sort(
                key=lambda state: (
                    self._latency_score(state, len(candidates), horizon),
                    state.elapsed,
                    candidate_rank.get(state.first_target, len(candidates)),
                    tuple(candidate_rank.get(item, len(candidates)) for item in state.sequence),
                )
            )
            beam = expanded[: self.beam_width]
            if all(len(state.covered) == len(candidates) for state in beam):
                break

        if not beam:
            # Defensive fallback: nearest reachable candidate in the root BFS.
            candidate = min(candidates, key=lambda item: root_distance[item])
            return candidate, root_distance[candidate], len(candidates)

        final_horizon = max(state.elapsed for state in beam)

        best = min(
            beam,
            key=lambda state: (
                self._latency_score(state, len(candidates), final_horizon),
                state.elapsed,
                candidate_rank.get(state.first_target, len(candidates)),
            ),
        )
        return (
            best.first_target,
            self._latency_score(best, len(candidates), final_horizon),
            len(best.covered),
        )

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
            selected = self._select_first_target(observation)
            if selected is None:
                self._complete = True
                return Action.WAIT
            self._target, self._last_plan_latency, self._last_plan_targets = selected
            self._path = None
            self._path_version = -1
            self._targets_selected += 1
            self._plans_computed += 1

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
            selected = self._select_first_target(observation)
            if selected is None:
                self._complete = True
                return Action.WAIT
            self._target, self._last_plan_latency, self._last_plan_targets = selected
            self._path = None
            self._path_version = -1
            self._targets_selected += 1
            self._plans_computed += 1
            parent, _, _ = known_map_bfs_tree(
                observation, current, self._heading, self.handedness
            )
            self._path = reconstruct_known_map_path(parent, self._target)
            self._path_version = observation.known_map_version
            self._path_replans += 1
            if self._path is None or len(self._path) < 2:
                self._clear_target()
                return Action.WAIT

        action = action_between(current, self._path[1])
        self._heading = action
        self._navigation_steps += 1
        return action
