"""Small single-agent exploration runner for algorithm baseline groups.

The main Simulator is intentionally a dual-agent rendezvous simulator. This
runner provides a separate execution path for single-agent coverage baselines
(A1/A2/A4/A5) while preserving the same Environment, Agent, observation,
and movement rules. The policy still receives only AgentObservation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from maps.base_map import Position
from maps.grid_map import GridMap
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.movement import normalize_action, resolve_action
from simulation.records import Action, ActionOutcome


@dataclass(frozen=True)
class SingleAgentExplorationResult:
    completed: bool
    status: str
    steps: int
    max_steps: int
    start_position: Position
    final_position: Position
    move_count: int
    wait_count: int
    blocked_obstacle_count: int
    blocked_boundary_count: int
    unique_visited_cells: int
    total_free_cells: int
    coverage_ratio: float
    trajectory: tuple[Position, ...]
    visited_cells: tuple[Position, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "completed": self.completed,
            "status": self.status,
            "steps": self.steps,
            "max_steps": self.max_steps,
            "start_position": list(self.start_position),
            "final_position": list(self.final_position),
            "move_count": self.move_count,
            "wait_count": self.wait_count,
            "blocked_obstacle_count": self.blocked_obstacle_count,
            "blocked_boundary_count": self.blocked_boundary_count,
            "unique_visited_cells": self.unique_visited_cells,
            "total_free_cells": self.total_free_cells,
            "coverage_ratio": self.coverage_ratio,
            "trajectory": [list(position) for position in self.trajectory],
            "visited_cells": [list(position) for position in self.visited_cells],
        }


def run_single_agent_exploration(
    grid_map: GridMap,
    start_position: Position,
    policy: Any,
    *,
    max_steps: int = 10000,
    seed: int | None = None,
) -> SingleAgentExplorationResult:
    """Run one policy until its search is complete or the step limit is hit."""
    if isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 0:
        raise ValueError("max_steps must be a non-negative integer")
    if not grid_map.is_in_bounds(start_position) or not grid_map.is_free(start_position):
        raise ValueError(f"Single-agent start must be a traversable cell: {start_position}")
    if policy is None or not callable(getattr(policy, "select_action", None)):
        raise TypeError("policy must implement select_action(AgentObservation)")

    reset = getattr(policy, "reset", None)
    if callable(reset):
        reset(seed=seed)

    environment = Environment(grid_map)
    agent = Agent("A", start_position)
    agent.update_observation(
        environment.observe(start_position, observer_id="A", step=0)
    )

    step_count = 0
    while step_count < max_steps and not bool(getattr(policy, "is_complete", False)):
        decision = agent.decision_view(step_count)
        action = normalize_action(policy.select_action(decision))
        if action is Action.WAIT and bool(getattr(policy, "is_complete", False)):
            break

        result = resolve_action(environment, "A", agent.position, action)
        agent.apply_action_result(result)
        step_count += 1
        agent.update_observation(
            environment.observe(agent.position, observer_id="A", step=step_count)
        )

    completed = bool(getattr(policy, "is_complete", False))
    visited = tuple(sorted(agent.visited_cells, key=lambda p: (p[1], p[0])))
    return SingleAgentExplorationResult(
        completed=completed,
        status="completed" if completed else "timeout",
        steps=step_count,
        max_steps=max_steps,
        start_position=tuple(start_position),
        final_position=agent.position,
        move_count=agent.move_count,
        wait_count=agent.wait_count,
        blocked_obstacle_count=agent.blocked_obstacle_count,
        blocked_boundary_count=agent.blocked_boundary_count,
        unique_visited_cells=len(visited),
        total_free_cells=grid_map.free_cell_count,
        coverage_ratio=(len(visited) / grid_map.free_cell_count if grid_map.free_cell_count else 0.0),
        trajectory=tuple(agent.trajectory),
        visited_cells=visited,
    )
