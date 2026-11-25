"""DFS with shortest-path return to pending branches and frontier fallback."""

from __future__ import annotations

from collections import deque

from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState
from algorithms.dfs import DepthFirstExplorationPolicy
from algorithms.directional_search import (
    ACTION_DELTAS,
    action_between,
    is_known_frontier,
    known_map_shortest_path,
    relative_action_order,
    reconstruct_known_map_path,
)


class ShortestBacktrackingDFS(DepthFirstExplorationPolicy):
    """Left/right-priority DFS with map-aware shortest-path backtracking.

    Scheme C is implemented in two layers:
    1. Prefer the nearest ancestor on the active DFS stack that still has a
       known-FREE, undiscovered branch. Navigate to it by a shortest path in
       the agent's known map.
    2. If the active stack has no pending branch, navigate to the nearest
       reachable global frontier (known FREE adjacent to an unknown cell),
       then start a new DFS tree segment there.

    DFS branch order remains L-F-R for left priority and R-F-L for right
    priority. Navigation only traverses known-FREE cells. No shared map,
    other-agent position, or ground-truth information is used.
    """

    name = "short_dfs"
    VERSION = "1.0"

    def __init__(self, handedness: str = "left") -> None:
        super().__init__(handedness=handedness)

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._track_branches = False
        self._possible_branches = []
        self._route_target: Position | None = None
        self._route_kind: str | None = None
        self._route_path: list[Position] | deque[Position] | None = None
        self._route_map_version = -1
        self._stack_backtrack_events = 0
        self._stack_backtrack_moves = 0
        self._frontier_relocation_events = 0
        self._frontier_relocation_moves = 0
        self._estimated_saved_moves = 0
        self._path_replans = 0

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update({
            "version": self.VERSION,
            "algorithm": self.name,
            "search_structure": "dfs_stack_with_frontier_fallback",
            "frontier_rule": "known_free_undiscovered_neighbors_then_global_unknown_boundary",
            "backtracking": "hybrid_shortest_path",
            "stack_target_policy": "nearest_pending_ancestor_branch",
            "fallback_target_policy": "nearest_reachable_global_frontier",
            "navigation": "bfs_shortest_path_over_private_known_free_map",
            "stack_backtrack_events": self._stack_backtrack_events,
            "stack_backtrack_moves": self._stack_backtrack_moves,
            "frontier_relocation_events": self._frontier_relocation_events,
            "frontier_relocation_moves": self._frontier_relocation_moves,
            "estimated_saved_moves_vs_parent_stack": self._estimated_saved_moves,
            "path_replans": self._path_replans,
        })
        return config

    def _has_pending_known_branch(
        self, observation: AgentObservation, position: Position
    ) -> bool:
        x, y = position
        for dx, dy in ACTION_DELTAS.values():
            neighbor = (x + dx, y + dy)
            if (
                observation.known_state(neighbor) is CellState.FREE
                and neighbor not in self._discovered
                and not observation.has_visited(neighbor)
            ):
                return True
        return False

    def _start_route(
        self,
        target: Position,
        kind: str,
        path: list[Position],
        observation: AgentObservation | None = None,
    ) -> None:
        self._route_target = target
        self._route_kind = kind
        self._route_path = path
        self._route_map_version = (
            observation.known_map_version if observation is not None else -1
        )
        if kind == "stack":
            self._stack_backtrack_events += 1
        else:
            self._frontier_relocation_events += 1

    def _clear_route(self) -> None:
        self._route_target = None
        self._route_kind = None
        self._route_path = None
        self._route_map_version = -1

    def _finish_route(self) -> None:
        target = self._route_target
        kind = self._route_kind
        if target is None:
            self._clear_route()
            return

        target_index = self._stack_position_index(target) if target is not None else None
        if kind == "stack" and target_index is not None:
            self._truncate_stack(target_index)
        else:
            # The DFS stack is exhausted before the global-frontier fallback.
            # Begin a new DFS tree segment at the selected frontier.
            self._set_stack([target])
            self._parent[target] = None
            self._discovered.add(target)
            self._approach_seen.add(target)
        self._clear_route()

    def _advance_route(self, observation: AgentObservation) -> Action | None:
        target = self._route_target
        if target is None:
            return None

        current = observation.position
        if current == target:
            self._finish_route()
            return None

        if self._route_kind == "frontier" and not is_known_frontier(
            observation, target
        ):
            # New observations can invalidate a frontier before it is reached.
            self._clear_route()
            return None

        path = self._route_path
        if path and len(path) > 1 and path[1] == current:
            if not isinstance(path, deque):
                path = deque(path)
            path.popleft()
        elif not path or path[0] != current:
            path = None

        if path is None or self._route_map_version != observation.known_map_version:
            path = known_map_shortest_path(
                observation, current, target, self._heading, self.handedness
            )
            self._route_map_version = observation.known_map_version
            self._path_replans += 1

        if path is None or len(path) < 2:
            self._clear_route()
            return None

        self._route_path = path
        action = action_between(current, path[1])
        self._heading = action
        if self._route_kind == "stack":
            self._stack_backtrack_moves += 1
        else:
            self._frontier_relocation_moves += 1
        return action

    def select_action(self, observation: AgentObservation) -> Action:
        self._track_branches = (type(self) is ShortestBacktrackingDFS
                                and getattr(observation, "_static_terrain", False))
        if self._complete:
            return Action.WAIT
        if self._route_target is not None:
            route_action = self._advance_route(observation)
            if route_action is not None:
                return route_action
        return super().select_action(observation)

    def _append_stack(self, position):
        super()._append_stack(position)
        if self._track_branches:
            self._possible_branches.append(position)

    def _set_stack(self, positions):
        super()._set_stack(positions)
        if self._track_branches:
            self._possible_branches = list(positions)

    def _truncate_stack(self, last_index):
        if self._track_branches:
            while (self._possible_branches
                   and self._stack_index[self._possible_branches[-1]] > last_index):
                self._possible_branches.pop()
        super()._truncate_stack(last_index)

    def _has_stack_candidate(self, observation):
        # Each visited ancestor already observed all four neighbours. Once
        # exhausted it cannot regain a branch in a static verification run.
        while self._possible_branches:
            node = self._possible_branches[-1]
            if self._has_pending_known_branch(observation, node):
                return True
            self._possible_branches.pop()
        return False

    def _select_backtrack_action(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        has_ancestor = self._track_branches and self._has_stack_candidate(observation)
        return self._search_backtrack_layers(
            observation, current,
            lambda node: observation.known_state(node) is CellState.FREE,
            lambda node: self._has_pending_known_branch(observation, node),
            lambda node: is_known_frontier(observation, node),
            possible_ancestors=not self._track_branches or has_ancestor,
            need_frontier=not has_ancestor,
        )

    def _search_backtrack_layers(self, observation, current, is_free, has_branch,
                                 is_frontier, *, possible_ancestors=True, need_frontier=True):
        """Compare stack depths only within the nearest eligible BFS layer."""
        if not is_free(current):
            return None
        self._ensure_stack_index()
        stack_index = self._stack_index
        last_index = len(self._stack) - 1
        deltas = tuple(ACTION_DELTAS[action] for action in
                       relative_action_order(self._heading, self.handedness))
        queue = deque([current])
        parent = {current: None}
        first_frontier = None
        while queue:
            best_index = -1
            for _ in range(len(queue)):
                node = queue.popleft()
                index = stack_index.get(node, -1)
                if best_index < index < last_index and has_branch(node):
                    best_index = index
                if need_frontier and first_frontier is None and node != current and is_frontier(node):
                    first_frontier = node
                x, y = node
                for dx, dy in deltas:
                    neighbor = (x + dx, y + dy)
                    if neighbor not in parent and is_free(neighbor):
                        parent[neighbor] = node
                        queue.append(neighbor)
            if best_index >= 0:
                target = self._stack[best_index]
                path = reconstruct_known_map_path(parent, target)
                self._estimated_saved_moves += max(0, last_index - best_index - (len(path) - 1))
                self._start_route(target, "stack", path, observation)
                return self._advance_route(observation)
            if first_frontier is not None and (last_index <= 0 or not possible_ancestors):
                break
        if first_frontier is not None:
            path = reconstruct_known_map_path(parent, first_frontier)
            self._start_route(first_frontier, "frontier", path, observation)
            return self._advance_route(observation)
        return None
