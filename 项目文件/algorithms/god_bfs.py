"""Centralized full-information BFS oracle for optimal dual-agent rendezvous.

This is an upper-bound baseline, not a deployable unknown-environment policy.
It knows the complete static map and both initial positions, then plans both
agents' routes jointly at the rendezvous-goal level.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Mapping

from maps.base_map import Position
from maps.grid_map import GridMap
from simulation.records import Action, AgentObservation
from algorithms.base_algorithm import BaseAlgorithm

# Deterministic BFS tie order. Coordinates use (x, y).
_ACTIONS: tuple[tuple[Action, Position], ...] = (
    (Action.UP, (0, -1)),
    (Action.RIGHT, (1, 0)),
    (Action.DOWN, (0, 1)),
    (Action.LEFT, (-1, 0)),
)


@dataclass(frozen=True)
class AgentRoute:
    start: Position
    goal: Position
    path: tuple[Position, ...]

    @property
    def moves(self) -> int:
        return max(0, len(self.path) - 1)


@dataclass(frozen=True)
class GodBFSPlan:
    route_a: AgentRoute
    route_b: AgentRoute
    rendezvous_steps: int
    objective: str = "minimum_synchronous_steps_to_same_orthogonal_or_clear_diagonal_cells"

    @property
    def rendezvous_pair(self) -> tuple[Position, Position]:
        return self.route_a.goal, self.route_b.goal


class GodBFSPlanner:
    """Find the minimum-time rendezvous plan using two ground-truth BFS runs.

    Each agent may move at most one four-neighbor edge per time step and may
    wait. Success includes same-cell, orthogonal-neighbor, and diagonal pairs
    whose two orthogonal side cells are both traversable. The earliest
    synchronized arrival for a valid endpoint pair (u, v) is
    max(dist_A[u], dist_B[v]); minimizing this quantity is globally optimal.
    """

    def __init__(self, grid_map: GridMap, start_a: Position, start_b: Position):
        self.grid_map = grid_map
        self.start_a = tuple(start_a)
        self.start_b = tuple(start_b)
        if not grid_map.is_free(self.start_a) or not grid_map.is_free(self.start_b):
            raise ValueError("GOD BFS starts must both be traversable cells.")

        self._dist_a, self._parent_a = self._bfs(self.start_a)
        if self.start_b not in self._dist_a:
            raise ValueError("GOD BFS requires both agents to start in the same four-connected component.")
        self._dist_b, self._parent_b = self._bfs(self.start_b)
        self.plan = self._build_optimal_plan()

    def _bfs(self, start: Position) -> tuple[dict[Position, int], dict[Position, Position | None]]:
        distances: dict[Position, int] = {start: 0}
        parents: dict[Position, Position | None] = {start: None}
        queue: deque[Position] = deque([start])
        while queue:
            x, y = queue.popleft()
            next_distance = distances[(x, y)] + 1
            for _, (dx, dy) in _ACTIONS:
                neighbor = (x + dx, y + dy)
                if neighbor in distances or not self.grid_map.is_free(neighbor):
                    continue
                distances[neighbor] = next_distance
                parents[neighbor] = (x, y)
                queue.append(neighbor)
        return distances, parents

    @staticmethod
    def _reconstruct_path(
        parents: Mapping[Position, Position | None], goal: Position
    ) -> tuple[Position, ...]:
        if goal not in parents:
            raise ValueError(f"Goal {goal} is unreachable from the corresponding start.")
        reverse_path: list[Position] = []
        current: Position | None = goal
        while current is not None:
            reverse_path.append(current)
            current = parents[current]
        reverse_path.reverse()
        return tuple(reverse_path)

    def _build_optimal_plan(self) -> GodBFSPlan:
        best_key: tuple[object, ...] | None = None
        best_pair: tuple[Position, Position] | None = None

        # Candidate B endpoints include same, orthogonal, and diagonal cells.
        # Diagonal pairs are accepted only if both corner-adjacent side cells
        # are free, matching the simulator's no-corner-cutting rule.
        offsets = (
            (0, 0), (0, -1), (1, 0), (0, 1), (-1, 0),
            (-1, -1), (1, -1), (1, 1), (-1, 1),
        )
        for endpoint_a, distance_a in self._dist_a.items():
            x, y = endpoint_a
            for dx, dy in offsets:
                endpoint_b = (x + dx, y + dy)
                distance_b = self._dist_b.get(endpoint_b)
                if distance_b is None:
                    continue
                if abs(dx) == 1 and abs(dy) == 1:
                    side_a = (x + dx, y)
                    side_b = (x, y + dy)
                    if not self.grid_map.is_free(side_a) or not self.grid_map.is_free(side_b):
                        continue
                rendezvous_preference = (
                    0 if dx == 0 and dy == 0
                    else 1 if abs(dx) + abs(dy) == 1
                    else 2
                )
                key = (
                    max(distance_a, distance_b),
                    rendezvous_preference,
                    distance_a + distance_b,
                    endpoint_a,
                    endpoint_b,
                )
                if best_key is None or key < best_key:
                    best_key = key
                    best_pair = (endpoint_a, endpoint_b)

        if best_key is None or best_pair is None:
            raise RuntimeError("No valid same-cell, orthogonal, or clear-diagonal rendezvous endpoint pair exists.")

        endpoint_a, endpoint_b = best_pair
        path_a = self._reconstruct_path(self._parent_a, endpoint_a)
        path_b = self._reconstruct_path(self._parent_b, endpoint_b)
        steps = max(len(path_a) - 1, len(path_b) - 1)
        return GodBFSPlan(
            route_a=AgentRoute(self.start_a, endpoint_a, path_a),
            route_b=AgentRoute(self.start_b, endpoint_b, path_b),
            rendezvous_steps=steps,
        )


class GodBFSAgentPolicy(BaseAlgorithm):
    """One agent's executor for a precomputed centralized GOD BFS plan."""

    name = "god"
    VERSION = "1.1"

    def __init__(self, planner: GodBFSPlanner, agent_id: str):
        if agent_id not in {"A", "B"}:
            raise ValueError("agent_id must be 'A' or 'B'.")
        self.planner = planner
        self.agent_id = agent_id
        self.route = planner.plan.route_a if agent_id == "A" else planner.plan.route_b

    def reset(self, seed: int | None = None) -> None:
        # The route is deterministic and is planned once before simulation.
        return None

    def get_config(self) -> dict[str, object]:
        return {
            "version": self.VERSION,
            "planner": "two_ground_truth_bfs_distance_fields",
            "agent_id": self.agent_id,
            "start": list(self.route.start),
            "goal": list(self.route.goal),
            "route_moves": self.route.moves,
            "optimal_joint_rendezvous_steps": self.planner.plan.rendezvous_steps,
            "rendezvous_pair": [list(p) for p in self.planner.plan.rendezvous_pair],
            "objective": self.planner.plan.objective,
            "movement": "four-neighbor; wait after early arrival",
            "information_scope": "oracle_full_map_and_both_initial_positions",
            "baseline_role": "centralized_perfect_information_upper_bound",
        }

    def select_action(self, observation: AgentObservation) -> Action:
        if observation.agent_id != self.agent_id:
            raise ValueError(
                f"GOD BFS policy for agent {self.agent_id} received observation for {observation.agent_id}."
            )
        step = observation.step
        path = self.route.path
        if step >= len(path) - 1:
            return Action.WAIT
        expected_position = path[step]
        if observation.position != expected_position:
            raise RuntimeError(
                "GOD BFS planned route diverged from simulation state: "
                f"agent={self.agent_id}, step={step}, expected={expected_position}, "
                f"actual={observation.position}."
            )
        next_x, next_y = path[step + 1]
        x, y = observation.position
        delta = (next_x - x, next_y - y)
        for action, action_delta in _ACTIONS:
            if delta == action_delta:
                return action
        raise RuntimeError(f"Invalid consecutive cells in GOD BFS path: {observation.position} -> {path[step + 1]}.")
