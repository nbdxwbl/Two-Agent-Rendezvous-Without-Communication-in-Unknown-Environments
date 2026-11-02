"""Agent state and strictly private exploration memory."""

from __future__ import annotations

from collections import Counter

from maps.base_map import Position
from simulation.records import (
    ActionOutcome,
    ActionResult,
    AgentObservation,
    CellState,
    LocalObservation,
    ObservationCell,
)


class Agent:
    """One agent with an independent map, visit history, and trajectory."""

    def __init__(self, agent_id: str, start_position: Position) -> None:
        if agent_id not in {"A", "B"}:
            raise ValueError("agent_id must be 'A' or 'B'.")
        self.agent_id = agent_id
        self.position = tuple(start_position)
        self.known_map: dict[Position, CellState] = {}
        self.visited_cells: set[Position] = {self.position}
        self.visit_counts: Counter[Position] = Counter({self.position: 1})
        self.trajectory: list[Position] = [self.position]
        self.observation_history: list[LocalObservation] = []
        self.action_history: list[ActionResult] = []
        self.blocked_actions: list[ActionResult] = []
        self.move_count = 0
        self.wait_count = 0
        self.blocked_obstacle_count = 0
        self.blocked_boundary_count = 0
        self.latest_observation: LocalObservation | None = None

    def update_observation(self, observation: LocalObservation) -> None:
        if observation.observer_id != self.agent_id:
            raise ValueError("An observation can only update its owning agent.")
        if observation.center != self.position:
            raise ValueError("Observation center must match the agent's current position.")
        for cell in observation.cells:
            self.known_map[cell.position] = cell.state
        self.latest_observation = observation
        self.observation_history.append(observation)

    def apply_action_result(self, result: ActionResult) -> None:
        if result.agent_id != self.agent_id:
            raise ValueError("Action result belongs to a different agent.")
        if result.origin != self.position:
            raise ValueError("Action result origin does not match current position.")

        self.action_history.append(result)
        self.position = result.final_position

        if result.outcome is ActionOutcome.MOVED:
            self.move_count += 1
            self.visited_cells.add(self.position)
            self.visit_counts[self.position] += 1
        elif result.outcome is ActionOutcome.WAITED:
            self.wait_count += 1
        elif result.outcome is ActionOutcome.BLOCKED_OBSTACLE:
            self.blocked_obstacle_count += 1
            self.blocked_actions.append(result)
        elif result.outcome is ActionOutcome.BLOCKED_BOUNDARY:
            self.blocked_boundary_count += 1
            self.blocked_actions.append(result)

        self.trajectory.append(self.position)

    def decision_view(self, step: int) -> AgentObservation:
        """Build an immutable snapshot for the strategy; no simulator or peer reference."""
        if self.latest_observation is None:
            raise RuntimeError("The agent must receive an initial observation first.")

        known_cells = tuple(
            ObservationCell(position, state)
            for position, state in sorted(
                self.known_map.items(), key=lambda item: (item[0][1], item[0][0])
            )
        )
        visited = tuple(sorted(self.visited_cells, key=lambda p: (p[1], p[0])))
        counts = tuple(
            (position, count)
            for position, count in sorted(
                self.visit_counts.items(), key=lambda item: (item[0][1], item[0][0])
            )
        )
        return AgentObservation(
            agent_id=self.agent_id,
            step=step,
            position=self.position,
            known_cells=known_cells,
            visited_cells=visited,
            visit_counts=counts,
            trajectory=tuple(self.trajectory),
            latest_observation=self.latest_observation,
        )

    @property
    def known_boundary_cells(self) -> set[Position]:
        return {
            position for position, state in self.known_map.items()
            if state is CellState.BOUNDARY
        }

    def statistics(self, total_free_cells: int) -> dict[str, int | float]:
        unique_visited = len(self.visited_cells)
        known_free = sum(state is CellState.FREE for state in self.known_map.values())
        known_obstacles = sum(state is CellState.OBSTACLE for state in self.known_map.values())
        return {
            "move_count": self.move_count,
            "wait_count": self.wait_count,
            "blocked_obstacle_count": self.blocked_obstacle_count,
            "blocked_boundary_count": self.blocked_boundary_count,
            "blocked_action_count": len(self.blocked_actions),
            "unique_visited_cells": unique_visited,
            "visited_cell_ratio": unique_visited / total_free_cells if total_free_cells else 0.0,
            "known_free_cells": known_free,
            "known_obstacle_cells": known_obstacles,
            "known_boundary_markers": len(self.known_boundary_cells),
        }
