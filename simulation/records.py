"""Typed records shared by the dual-agent simulation components."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from enum import Enum, IntEnum
from collections.abc import Sequence
from typing import AbstractSet, Any

from maps.base_map import Position


class CellState(IntEnum):
    """Knowledge state of a coordinate in an agent's private map."""

    UNKNOWN = -1
    FREE = 0
    OBSTACLE = 1


class Action(str, Enum):
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    WAIT = "wait"


class ActionOutcome(str, Enum):
    MOVED = "moved"
    WAITED = "waited"
    BLOCKED_OBSTACLE = "blocked_obstacle"
    BLOCKED_BOUNDARY = "blocked_boundary"


class SimulationStatus(str, Enum):
    RUNNING = "running"
    SUCCESS_SAME_CELL = "success_same_cell"
    SUCCESS_ADJACENT = "success_adjacent"
    SUCCESS_DIAGONAL = "success_diagonal"
    UNREACHABLE = "unreachable"
    TIMEOUT = "timeout"

    @property
    def is_terminal(self) -> bool:
        return self is not SimulationStatus.RUNNING

    @property
    def is_success(self) -> bool:
        return self in {
            SimulationStatus.SUCCESS_SAME_CELL,
            SimulationStatus.SUCCESS_ADJACENT,
            SimulationStatus.SUCCESS_DIAGONAL,
        }


@dataclass(frozen=True, slots=True)
class ObservationCell:
    position: Position
    state: CellState

    def to_dict(self) -> dict[str, Any]:
        return {"position": list(self.position), "state": self.state.name}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ObservationCell":
        state_value = data["state"]
        # Historical recordings may contain the removed boundary state.
        # Normalize on import; it must never reach a policy as a distinct cell.
        if state_value == "BOUNDARY" or state_value == 2:
            state = CellState.OBSTACLE
        else:
            state = CellState[state_value] if isinstance(state_value, str) else CellState(state_value)
        return cls(tuple(data["position"]), state)


@dataclass(frozen=True, slots=True)
class LocalObservation:
    """One five-cell cross-shaped observation; no other-agent data is included."""

    observer_id: str
    step: int
    center: Position
    cells: tuple[ObservationCell, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "observer_id": self.observer_id,
            "step": self.step,
            "center": list(self.center),
            "cells": [cell.to_dict() for cell in self.cells],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LocalObservation":
        return cls(
            observer_id=data["observer_id"],
            step=int(data["step"]),
            center=tuple(data["center"]),
            cells=tuple(ObservationCell.from_dict(item) for item in data["cells"]),
        )


@dataclass(frozen=True, init=False)
class AgentObservation:
    """Immutable decision input exposing only one agent's private knowledge."""

    agent_id: str
    step: int
    position: Position
    _known_cells_view: Sequence[ObservationCell]
    _visited_cells_view: AbstractSet[Position]
    _visit_counts_view: Sequence[tuple[Position, int]]
    _trajectory_view: Sequence[Position]
    latest_observation: LocalObservation
    _known_map_snapshot: Any = None
    _visited_snapshot: Any = None
    known_map_version: int = 0
    known_free_version: int = 0

    def __init__(
        self,
        agent_id: str,
        step: int,
        position: Position,
        known_cells: Sequence[ObservationCell],
        visited_cells: AbstractSet[Position] | Sequence[Position],
        visit_counts: Sequence[tuple[Position, int]],
        trajectory: Sequence[Position],
        latest_observation: LocalObservation,
        *,
        _known_map_snapshot: Any = None,
        _visited_snapshot: Any = None,
        known_map_version: int = 0,
        known_free_version: int | None = None,
    ) -> None:
        # Keep the original public constructor keywords while allowing the
        # simulator to pass lazy step-bounded views internally.
        object.__setattr__(self, "agent_id", agent_id)
        object.__setattr__(self, "step", int(step))
        object.__setattr__(self, "position", tuple(position))
        object.__setattr__(self, "_known_cells_view", known_cells)
        object.__setattr__(self, "_visited_cells_view", visited_cells)
        object.__setattr__(self, "_visit_counts_view", visit_counts)
        object.__setattr__(self, "_trajectory_view", trajectory)
        object.__setattr__(self, "latest_observation", latest_observation)
        object.__setattr__(self, "_known_map_snapshot", _known_map_snapshot)
        object.__setattr__(self, "_visited_snapshot", _visited_snapshot)
        object.__setattr__(self, "known_map_version", int(known_map_version))
        # Older callers and test doubles only provide known_map_version.
        # Falling back to it preserves their historical cache invalidation.
        object.__setattr__(
            self,
            "known_free_version",
            int(known_map_version if known_free_version is None else known_free_version),
        )

    @cached_property
    def known_cells(self) -> tuple[ObservationCell, ...]:
        """Return the original tuple-style API, materialized only on demand."""
        return tuple(self._known_cells_view)

    @cached_property
    def visited_cells(self) -> tuple[Position, ...]:
        return tuple(self._visited_cells_view)

    @cached_property
    def visit_counts(self) -> tuple[tuple[Position, int], ...]:
        return tuple(self._visit_counts_view)

    @cached_property
    def trajectory(self) -> tuple[Position, ...]:
        return tuple(self._trajectory_view)

    @property
    def visited_cell_count(self) -> int:
        """Count the immutable view without sorting/materializing its cells."""
        return len(self._visited_cells_view)

    @property
    def known_map(self) -> dict[Position, CellState]:
        """Return a defensive, independent dictionary for external policies."""
        return {cell.position: cell.state for cell in self.known_cells}

    def known_state(self, position: Position) -> CellState | None:
        """Look up one cell without materializing the complete private map."""
        if self._known_map_snapshot is not None:
            return self._known_map_snapshot.get(position)
        return self.known_map.get(position)

    def _iter_known_items(self):
        """Yield this decision's known map without public-order sorting.

        This private fast path is for algorithms that only need to build a set
        or occupancy mask. Public ``known_cells`` and ``known_map`` retain their
        original deterministic/defensive semantics.
        """
        snapshot = self._known_map_snapshot
        iterator = getattr(snapshot, "iter_items_unsorted", None)
        if callable(iterator):
            yield from iterator()
            return
        for cell in self._known_cells_view:
            yield cell.position, cell.state

    def has_visited(self, position: Position) -> bool:
        """Test historical visitation without copying the complete visited set."""
        if self._visited_snapshot is not None:
            return position in self._visited_snapshot
        return position in self.visited_cells

    @cached_property
    def known_free_cells(self) -> tuple[Position, ...]:
        return tuple(
            cell.position for cell in self.known_cells
            if cell.state is CellState.FREE
        )


@dataclass(frozen=True, slots=True)
class ActionResult:
    agent_id: str
    action: Action
    origin: Position
    target: Position
    final_position: Position
    outcome: ActionOutcome
    block_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "action": self.action.value,
            "origin": list(self.origin),
            "target": list(self.target),
            "final_position": list(self.final_position),
            "outcome": self.outcome.value,
            "block_reason": self.block_reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ActionResult":
        return cls(
            agent_id=data["agent_id"],
            action=Action(data["action"]),
            origin=tuple(data["origin"]),
            target=tuple(data["target"]),
            final_position=tuple(data["final_position"]),
            outcome=ActionOutcome(data["outcome"]),
            block_reason=data.get("block_reason"),
        )


@dataclass(frozen=True, slots=True)
class StepRecord:
    """One atomic joint-action transition. Step zero records initialization."""

    step: int
    position_a_before: Position
    position_b_before: Position
    action_a: Action | None
    action_b: Action | None
    result_a: ActionResult | None
    result_b: ActionResult | None
    position_a_after: Position
    position_b_after: Position
    observation_a_before: LocalObservation
    observation_b_before: LocalObservation
    observation_a_after: LocalObservation
    observation_b_after: LocalObservation
    manhattan_distance: int
    status: SimulationStatus
    event: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "position_a_before": list(self.position_a_before),
            "position_b_before": list(self.position_b_before),
            "action_a": self.action_a.value if self.action_a else None,
            "action_b": self.action_b.value if self.action_b else None,
            "result_a": self.result_a.to_dict() if self.result_a else None,
            "result_b": self.result_b.to_dict() if self.result_b else None,
            "position_a_after": list(self.position_a_after),
            "position_b_after": list(self.position_b_after),
            "observation_a_before": self.observation_a_before.to_dict(),
            "observation_b_before": self.observation_b_before.to_dict(),
            "observation_a_after": self.observation_a_after.to_dict(),
            "observation_b_after": self.observation_b_after.to_dict(),
            "manhattan_distance": self.manhattan_distance,
            "status": self.status.value,
            "event": self.event,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StepRecord":
        return cls(
            step=int(data["step"]),
            position_a_before=tuple(data["position_a_before"]),
            position_b_before=tuple(data["position_b_before"]),
            action_a=Action(data["action_a"]) if data.get("action_a") else None,
            action_b=Action(data["action_b"]) if data.get("action_b") else None,
            result_a=ActionResult.from_dict(data["result_a"]) if data.get("result_a") else None,
            result_b=ActionResult.from_dict(data["result_b"]) if data.get("result_b") else None,
            position_a_after=tuple(data["position_a_after"]),
            position_b_after=tuple(data["position_b_after"]),
            observation_a_before=LocalObservation.from_dict(data["observation_a_before"]),
            observation_b_before=LocalObservation.from_dict(data["observation_b_before"]),
            observation_a_after=LocalObservation.from_dict(data["observation_a_after"]),
            observation_b_after=LocalObservation.from_dict(data["observation_b_after"]),
            manhattan_distance=int(data["manhattan_distance"]),
            status=SimulationStatus(data["status"]),
            event=data.get("event"),
        )


@dataclass(frozen=True, slots=True)
class SimulationSummary:
    status: SimulationStatus
    success: bool
    steps: int
    max_steps: int
    initial_distance: int
    final_distance: int
    map_width: int
    map_height: int
    map_free_cells: int
    elapsed_seconds: float
    started_at: str
    finished_at: str
    agent_a: dict[str, Any]
    agent_b: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "success": self.success,
            "steps": self.steps,
            "max_steps": self.max_steps,
            "initial_distance": self.initial_distance,
            "final_distance": self.final_distance,
            "map_width": self.map_width,
            "map_height": self.map_height,
            "map_free_cells": self.map_free_cells,
            "elapsed_seconds": self.elapsed_seconds,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "agent_a": self.agent_a,
            "agent_b": self.agent_b,
        }
