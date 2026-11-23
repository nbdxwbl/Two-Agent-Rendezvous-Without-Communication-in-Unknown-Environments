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
)
from simulation.snapshots import (
    KnownCellsSnapshot,
    KnownMapSnapshot,
    PackedTrajectory,
    PackedVisitEvents,
    StepCountIndex,
    TrajectorySnapshot,
    VisitedCellsSnapshot,
    VisitCountsSnapshot,
)


class Agent:
    """One agent with an independent map, visit history, and trajectory.

    Internal histories are append-only. Decision views use step-bounded lazy
    snapshots so policy calls do not sort/copy the entire history every round.
    """

    def __init__(
        self,
        agent_id: str,
        start_position: Position,
        *,
        retain_history: bool = True,
    ) -> None:
        if agent_id not in {"A", "B"}:
            raise ValueError("agent_id must be 'A' or 'B'.")
        if not isinstance(retain_history, bool):
            raise TypeError("retain_history must be a bool.")
        self.agent_id = agent_id
        self.retain_history = retain_history
        self.position = tuple(start_position)
        self.known_map: dict[Position, CellState] = {}
        self.visited_cells: set[Position] = {self.position}
        self.visit_counts: Counter[Position] = Counter({self.position: 1})
        self.trajectory = (
            [self.position] if self.retain_history else PackedTrajectory((self.position,))
        )
        self.observation_history: list[LocalObservation] = []
        self.action_history: list[ActionResult] = []
        self.blocked_actions: list[ActionResult] = []
        self.move_count = 0
        self.wait_count = 0
        self.blocked_obstacle_count = 0
        self.blocked_boundary_count = 0
        self.latest_observation: LocalObservation | None = None

        # First-observed / first-visited step indexes make old decision views
        # stable even though the current agent state continues to grow.
        self._known_at: dict[Position, int] = {}
        self._visited_at: dict[Position, int] = {self.position: 0}
        self._visit_count_events: dict[Position, list[tuple[int, int]]] = {
            self.position: [(0, 1)]
        }
        self._known_count_by_step = StepCountIndex()
        self._known_version = 0
        # Changes only when the set of known-FREE cells changes.  Path
        # planners can use this narrower version to avoid replanning after a
        # newly observed obstacle, which cannot add a traversable shortcut.
        self._known_free_version = 0
        self._visited_count_by_step = StepCountIndex((0, 1))

    def update_observation(self, observation: LocalObservation) -> None:
        if observation.observer_id != self.agent_id:
            raise ValueError("An observation can only update its owning agent.")
        if observation.center != self.position:
            raise ValueError("Observation center must match the agent's current position.")

        step = int(observation.step)
        for cell in observation.cells:
            previous_state = self.known_map.get(cell.position)
            if previous_state is None:
                self._known_version += 1
                self._known_at[cell.position] = step
            if previous_state is not cell.state and (
                previous_state is CellState.FREE or cell.state is CellState.FREE
            ):
                self._known_free_version += 1
            self.known_map[cell.position] = cell.state

        self._visited_at.setdefault(self.position, step)
        self.latest_observation = observation
        if self.retain_history:
            self.observation_history.append(observation)
        self._known_count_by_step.append(step, len(self.known_map))
        self._visited_count_by_step.append(step, len(self.visited_cells))

    def apply_action_result(self, result: ActionResult) -> None:
        if result.agent_id != self.agent_id:
            raise ValueError("Action result belongs to a different agent.")
        if result.origin != self.position:
            raise ValueError("Action result origin does not match current position.")

        if self.retain_history:
            self.action_history.append(result)
        self.position = result.final_position

        if result.outcome is ActionOutcome.MOVED:
            self.move_count += 1
            self.visited_cells.add(self.position)
            self.visit_counts[self.position] += 1
            next_step = (self.latest_observation.step + 1) if self.latest_observation else len(self.trajectory)
            events = self._visit_count_events.get(self.position)
            if events is None:
                self._visit_count_events[self.position] = [(
                    next_step, self.visit_counts[self.position]
                )]
            elif (
                not self.retain_history
                and isinstance(events, list)
                and len(events) >= 8
            ):
                packed_events = PackedVisitEvents(events)
                packed_events.append((next_step, self.visit_counts[self.position]))
                self._visit_count_events[self.position] = packed_events
            else:
                events.append((next_step, self.visit_counts[self.position]))
        elif result.outcome is ActionOutcome.WAITED:
            self.wait_count += 1
        elif result.outcome is ActionOutcome.BLOCKED_OBSTACLE:
            self.blocked_obstacle_count += 1
            if self.retain_history:
                self.blocked_actions.append(result)
        elif result.outcome is ActionOutcome.BLOCKED_BOUNDARY:
            self.blocked_boundary_count += 1
            if self.retain_history:
                self.blocked_actions.append(result)

        self.trajectory.append(self.position)

    def decision_view(self, step: int) -> AgentObservation:
        """Return a read-only, time-consistent view of this agent's own state."""
        if self.latest_observation is None:
            raise RuntimeError("The agent must receive an initial observation first.")

        snapshot_step = int(step)
        known_map_view = KnownMapSnapshot(
            self.known_map, self._known_at, snapshot_step, self._known_count_by_step
        )
        visited_view = VisitedCellsSnapshot(
            self._visited_at, snapshot_step, self._visited_count_by_step
        )
        return AgentObservation(
            agent_id=self.agent_id,
            step=snapshot_step,
            position=self.position,
            known_cells=KnownCellsSnapshot(known_map_view),
            visited_cells=visited_view,
            visit_counts=VisitCountsSnapshot(
                self._visit_count_events, snapshot_step, self._visited_count_by_step
            ),
            trajectory=TrajectorySnapshot(self.trajectory, snapshot_step),
            latest_observation=self.latest_observation,
            _known_map_snapshot=known_map_view,
            _visited_snapshot=visited_view,
            known_map_version=self._known_version,
            known_free_version=self._known_free_version,
        )

    def statistics(self, total_free_cells: int) -> dict[str, int | float]:
        unique_visited = len(self.visited_cells)
        known_free = sum(state is CellState.FREE for state in self.known_map.values())
        known_obstacles = sum(state is CellState.OBSTACLE for state in self.known_map.values())
        return {
            "move_count": self.move_count,
            "wait_count": self.wait_count,
            "blocked_obstacle_count": self.blocked_obstacle_count,
            "blocked_boundary_count": self.blocked_boundary_count,
            "blocked_action_count": self.blocked_obstacle_count + self.blocked_boundary_count,
            "unique_visited_cells": unique_visited,
            "visited_cell_ratio": unique_visited / total_free_cells if total_free_cells else 0.0,
            "known_free_cells": known_free,
            "known_obstacle_cells": known_obstacles,
        }
