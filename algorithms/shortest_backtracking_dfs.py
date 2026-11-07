"""DFS with shortest-path return to pending branches and frontier fallback."""

from __future__ import annotations

from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState
from algorithms.dfs import DepthFirstExplorationPolicy
from algorithms.directional_search import (
    ACTION_DELTAS,
    action_between,
    is_known_frontier,
    known_map_bfs_tree,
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

    name = "dfs_shortest_backtracking"
    VERSION = "1.0"

    def __init__(
        self,
        handedness: str = "left",
        initial_heading: Action | str = Action.UP,
    ) -> None:
        super().__init__(handedness=handedness, initial_heading=initial_heading)

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._route_target: Position | None = None
        self._route_kind: str | None = None
        self._route_path: list[Position] | None = None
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

        if kind == "stack" and target in self._stack:
            self._stack = self._stack[: self._stack.index(target) + 1]
        else:
            # The DFS stack is exhausted before the global-frontier fallback.
            # Begin a new DFS tree segment at the selected frontier.
            self._stack = [target]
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
            path = path[1:]
        elif not path or path[0] != current:
            path = None

        if path is None or self._route_map_version != observation.known_map_version:
            parent, _, _ = known_map_bfs_tree(
                observation, current, self._heading, self.handedness
            )
            path = reconstruct_known_map_path(parent, target)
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
        if self._complete:
            return Action.WAIT
        if self._route_target is not None:
            route_action = self._advance_route(observation)
            if route_action is not None:
                return route_action
        return super().select_action(observation)

    def _select_backtrack_action(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        parent, distance, visit_order = known_map_bfs_tree(
            observation, current, self._heading, self.handedness
        )

        # Layer 1: choose the closest reachable ancestor with a pending branch.
        stack_candidates: list[tuple[int, int, Position, int]] = []
        for index, node in enumerate(self._stack[:-1]):
            if node not in distance or not self._has_pending_known_branch(
                observation, node
            ):
                continue
            stack_distance = len(self._stack) - 1 - index
            stack_candidates.append((distance[node], -index, node, stack_distance))

        if stack_candidates:
            _, negative_index, target, stack_distance = min(
                stack_candidates
            )
            stack_index = -negative_index
            path = reconstruct_known_map_path(parent, target)
            if path is not None and len(path) > 1:
                self._estimated_saved_moves += max(
                    0, stack_distance - (len(path) - 1)
                )
                self._start_route(
                    target, "stack", path, observation
                )
                return self._advance_route(observation)

        # Layer 2: the DFS stack has no pending known branch. Move to the
        # nearest reachable global frontier and continue exploration there.
        for target in visit_order:
            if target == current or not is_known_frontier(observation, target):
                continue
            path = reconstruct_known_map_path(parent, target)
            if path is None or len(path) < 2:
                continue
            self._start_route(target, "frontier", path, observation=observation)
            return self._advance_route(observation)

        # No pending DFS branch or reachable frontier remains in the private map.
        return None
