"""Typed records shared by the dual-agent simulation components."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Any

from maps.base_map import Position


class CellState(IntEnum):
    """Knowledge state of a coordinate in an agent's private map."""

    UNKNOWN = -1
    FREE = 0
    OBSTACLE = 1
    BOUNDARY = 2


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
        }


@dataclass(frozen=True)
class ObservationCell:
    position: Position
    state: CellState

    def to_dict(self) -> dict[str, Any]:
        return {"position": list(self.position), "state": self.state.name}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ObservationCell":
        state_value = data["state"]
        state = CellState[state_value] if isinstance(state_value, str) else CellState(state_value)
        return cls(tuple(data["position"]), state)


@dataclass(frozen=True)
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


@dataclass(frozen=True)
class AgentObservation:
    """Immutable decision input exposing only one agent's private knowledge."""

    agent_id: str
    step: int
    position: Position
    known_cells: tuple[ObservationCell, ...]
    visited_cells: tuple[Position, ...]
    visit_counts: tuple[tuple[Position, int], ...]
    trajectory: tuple[Position, ...]
    latest_observation: LocalObservation

    @property
    def known_map(self) -> dict[Position, CellState]:
        """Return a defensive copy of the agent's known cells."""
        return {cell.position: cell.state for cell in self.known_cells}

    @property
    def known_boundaries(self) -> tuple[Position, ...]:
        return tuple(
            cell.position for cell in self.known_cells
            if cell.state is CellState.BOUNDARY
        )

    @property
    def known_free_cells(self) -> tuple[Position, ...]:
        return tuple(
            cell.position for cell in self.known_cells
            if cell.state is CellState.FREE
        )


@dataclass(frozen=True)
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


@dataclass(frozen=True)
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


@dataclass(frozen=True)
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
