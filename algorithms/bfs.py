"""Online left-/right-priority breadth-first exploration on a partial map."""

from __future__ import annotations

from collections import deque

from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState
from algorithms.base_algorithm import BaseAlgorithm
from algorithms.directional_search import (
    action_between,
    known_free_neighbors,
    known_map_distance_field,
    next_step_from_distance_field,
    normalize_heading,
    local_frontier_candidates,
    wall_contact_decision,
    ACTION_DELTAS,
)


class BreadthFirstExplorationPolicy(BaseAlgorithm):
    """Frontier-aware online BFS with physical navigation to queue targets.

    The agent first continues straight until the preferred hand-side wall is
    observed or its forward cell is blocked. If it hits a front wall, it steps
    around it to establish the requested hand side when possible. BFS then
    expands queue nodes and enqueues known-FREE neighbors in relative
    L-F-R-B or R-F-L-B order. It physically follows a shortest known-map path
    to the queue head, executing one edge per time step. Therefore handedness
    controls BFS discovery/tie order, while the shortest-path navigation
    between queue nodes is not guaranteed to trace the wall continuously.

    This explicitly separates the BFS search queue from the actual movement
    trajectory; queue operations are not counted as movement steps.
    """

    name = "bfs"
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
        self._queue: deque[Position] = deque()
        self._discovered: set[Position] = set()
        self._expanded: set[Position] = set()
        self._parent: dict[Position, Position | None] = {}
        self._complete = False
        self._wall_contacted = False
        self._approach_seen: set[Position] = set()
        self._distance_cache_target: Position | None = None
        self._distance_cache_version = -1
        self._distance_cache: dict[Position, int] | None = None

    @property
    def wall_contacted(self) -> bool:
        return self._wall_contacted

    @property
    def is_complete(self) -> bool:
        return self._complete

    @property
    def search_queue(self) -> tuple[Position, ...]:
        return tuple(self._queue)

    @property
    def parent_map(self) -> dict[Position, Position | None]:
        return dict(self._parent)

    def get_config(self) -> dict[str, object]:
        return {
            "version": self.VERSION,
            "handedness": self.handedness,
            "initial_heading": self.initial_heading.value,
            "search_structure": "bfs_queue",
            "neighbor_order": (
                "left_forward_right_back" if self.handedness == "left"
                else "right_forward_left_back"
            ),
            "frontier_rule": "enqueue_known_free_undiscovered_neighbors",
            "physical_navigation": "known_map_reverse_bfs_distance_field_cached_until_new_knowledge",
            "initial_motion": "straight_until_front_wall_or_known_loop",
            "wall_following": "left_hand" if self.handedness == "left" else "right_hand",
            "wall_contacted": self._wall_contacted,
            "information_scope": "private_known_map_only",
        }

    def _clear_distance_cache(self) -> None:
        self._distance_cache_target = None
        self._distance_cache_version = -1
        self._distance_cache = None

    def _initialize(self, start: Position) -> None:
        if not self._queue:
            self._queue.append(start)
            self._discovered.add(start)
            self._parent[start] = None
            self._approach_seen.add(start)

    def _expand(self, observation: AgentObservation, current: Position) -> None:
        # Physical transit through a cell does not necessarily mean BFS has
        # discovered/expanded it. Only the policy's own search set prevents
        # duplicate queue insertion; visited_cells remains an independent
        # physical-history statistic.
        candidates = [
            item for item in known_free_neighbors(
                observation, current, self._heading, self.handedness,
                include_back=True,
            )
            if item[1] not in self._discovered
        ]
        candidates = local_frontier_candidates(candidates)
        for _, neighbor in candidates:
            self._discovered.add(neighbor)
            self._parent[neighbor] = current
            self._queue.append(neighbor)
        self._expanded.add(current)

    def select_action(self, observation: AgentObservation) -> Action:
        current = observation.position
        self._initialize(current)

        # Expand the current queue head before selecting the next physical
        # action. During the initial approach, the forward neighbor is moved
        # to the front of the queue so the agent keeps its initial heading.
        if self._queue and self._queue[0] == current and current not in self._expanded:
            self._queue.popleft()
            self._expand(observation, current)

        if not self._wall_contacted:
            dx, dy = ACTION_DELTAS[self._heading]
            forward_target = (current[0] + dx, current[1] + dy)
            forward_state = observation.known_state(forward_target)
            contacted, alignment_action = wall_contact_decision(
                observation, self._heading, self.handedness
            )
            if not contacted and forward_state is CellState.FREE and forward_target not in self._approach_seen:
                if forward_target in self._queue:
                    self._queue.remove(forward_target)
                if forward_target not in self._discovered:
                    self._discovered.add(forward_target)
                    self._parent[forward_target] = current
                if forward_target not in self._expanded:
                    self._queue.appendleft(forward_target)
                self._approach_seen.add(forward_target)
                self._clear_distance_cache()
                return self._heading
            if contacted:
                self._wall_contacted = True
                if alignment_action is not None:
                    adx, ady = ACTION_DELTAS[alignment_action]
                    alignment_target = (current[0] + adx, current[1] + ady)
                    if alignment_target in self._queue:
                        self._queue.remove(alignment_target)
                    if alignment_target not in self._discovered:
                        self._discovered.add(alignment_target)
                        self._parent[alignment_target] = current
                    if alignment_target not in self._expanded:
                        self._queue.appendleft(alignment_target)
                        self._heading = alignment_action
                        self._clear_distance_cache()
                        return alignment_action

        # A queued node is expanded only when the physical agent reaches it.
        while self._queue:
            target = self._queue[0]
            if target == current:
                self._queue.popleft()
                self._clear_distance_cache()
                if current not in self._expanded:
                    self._expand(observation, current)
                continue

            # Reuse a reverse-BFS distance field while the private map and
            # queue target remain unchanged. Each successful move then needs
            # only four constant-time neighbor checks instead of a new search.
            if (
                self._distance_cache is None
                or self._distance_cache_target != target
                or self._distance_cache_version != observation.known_map_version
                or current not in self._distance_cache
            ):
                self._distance_cache = known_map_distance_field(
                    observation, current, target
                )
                self._distance_cache_target = target
                self._distance_cache_version = observation.known_map_version

            if self._distance_cache is None:
                # Defensive recovery for inconsistent or externally altered
                # observations. Normally a queued target remains reachable.
                self._queue.popleft()
                self._clear_distance_cache()
                continue

            next_step = next_step_from_distance_field(
                observation,
                current,
                target,
                self._heading,
                self.handedness,
                self._distance_cache,
            )
            if next_step is None:
                self._queue.popleft()
                self._clear_distance_cache()
                continue
            action, _ = next_step
            self._heading = action
            return action

        self._complete = True
        return Action.WAIT


class LeftPriorityBFS(BreadthFirstExplorationPolicy):
    def __init__(self, initial_heading: Action | str = Action.UP) -> None:
        super().__init__(handedness="left", initial_heading=initial_heading)


class RightPriorityBFS(BreadthFirstExplorationPolicy):
    def __init__(self, initial_heading: Action | str = Action.UP) -> None:
        super().__init__(handedness="right", initial_heading=initial_heading)
