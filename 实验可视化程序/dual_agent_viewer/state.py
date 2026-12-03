from __future__ import annotations

from array import array
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

import numpy as np

from .data import ExperimentReader

UNKNOWN = -1
FREE = 0
OBSTACLE = 1
BOUNDARY = 2
_STATE_VALUES = {"UNKNOWN": UNKNOWN, "FREE": FREE, "OBSTACLE": OBSTACLE, "BOUNDARY": BOUNDARY}


@dataclass
class ReplayState:
    known_a: np.ndarray
    known_b: np.ndarray
    route_a: array
    route_b: array
    explored_codes: np.ndarray
    position_a: tuple[int, int] | None = None
    position_b: tuple[int, int] | None = None
    step: int = -1
    distance: int | None = None
    status: str = "not loaded"
    action_a: str = "-"
    action_b: str = "-"
    outcome_a: str = "-"
    outcome_b: str = "-"

    @classmethod
    def empty(cls, height: int, width: int) -> "ReplayState":
        return cls(
            known_a=np.full((height, width), UNKNOWN, dtype=np.int8),
            known_b=np.full((height, width), UNKNOWN, dtype=np.int8),
            route_a=array("i"),
            route_b=array("i"),
            explored_codes=np.zeros((height, width), dtype=np.uint8),
        )


class ReplayController:
    """Incremental state reconstruction with a small bounded checkpoint cache."""

    def __init__(self, reader: ExperimentReader, checkpoint_interval: int = 200, max_checkpoints: int = 4):
        self.reader = reader
        self.checkpoint_interval = max(1, int(checkpoint_interval))
        self.max_checkpoints = max(2, int(max_checkpoints))
        self.state = ReplayState.empty(reader.height, reader.width)
        self.current_index = -1
        self._checkpoints: OrderedDict[int, ReplayState] = OrderedDict()

    @staticmethod
    def _position(value: Any) -> tuple[int, int] | None:
        if not isinstance(value, (list, tuple)) or len(value) < 2:
            return None
        return int(value[0]), int(value[1])

    def _apply_observation(self, target: np.ndarray, observation: Any, agent_bit: int) -> None:
        if not isinstance(observation, dict):
            return
        cells = observation.get("cells", [])
        if not isinstance(cells, list):
            return
        height, width = target.shape
        for cell in cells:
            if not isinstance(cell, dict):
                continue
            pos = self._position(cell.get("position"))
            if pos is None:
                continue
            x, y = pos
            if 0 <= x < width and 0 <= y < height:
                state_name = str(cell.get("state", "UNKNOWN")).upper()
                value = _STATE_VALUES.get(state_name, UNKNOWN)
                target[y, x] = value
                if value == FREE:
                    self.state.explored_codes[y, x] = int(self.state.explored_codes[y, x]) | agent_bit
                else:
                    self.state.explored_codes[y, x] = int(self.state.explored_codes[y, x]) & (0xFF ^ agent_bit)

    def _apply_record(self, index: int, record: dict[str, Any]) -> None:
        self._apply_observation(self.state.known_a, record.get("observation_a_after"), 1)
        self._apply_observation(self.state.known_b, record.get("observation_b_after"), 2)
        pos_a = self._position(record.get("position_a_after"))
        pos_b = self._position(record.get("position_b_after"))
        if pos_a is not None:
            self.state.position_a = pos_a
            self.state.route_a.extend(pos_a)
        if pos_b is not None:
            self.state.position_b = pos_b
            self.state.route_b.extend(pos_b)
        self.state.step = int(record.get("step", index))
        distance = record.get("manhattan_distance")
        self.state.distance = int(distance) if distance is not None else None
        self.state.status = str(record.get("status", "running"))
        self.state.action_a = str(record.get("action_a") or "-")
        self.state.action_b = str(record.get("action_b") or "-")
        result_a = record.get("result_a") or {}
        result_b = record.get("result_b") or {}
        self.state.outcome_a = str(result_a.get("outcome", "-")) if isinstance(result_a, dict) else "-"
        self.state.outcome_b = str(result_b.get("outcome", "-")) if isinstance(result_b, dict) else "-"
        self.current_index = index

    @staticmethod
    def _copy_state(state: ReplayState) -> ReplayState:
        return ReplayState(
            known_a=state.known_a.copy(),
            known_b=state.known_b.copy(),
            route_a=array("i", state.route_a),
            route_b=array("i", state.route_b),
            explored_codes=state.explored_codes.copy(),
            position_a=state.position_a,
            position_b=state.position_b,
            step=state.step,
            distance=state.distance,
            status=state.status,
            action_a=state.action_a,
            action_b=state.action_b,
            outcome_a=state.outcome_a,
            outcome_b=state.outcome_b,
        )

    def _remember_checkpoint(self, index: int) -> None:
        if index != 0 and index % self.checkpoint_interval != 0:
            return
        self._checkpoints[index] = self._copy_state(self.state)
        self._checkpoints.move_to_end(index)
        while len(self._checkpoints) > self.max_checkpoints:
            self._checkpoints.popitem(last=False)

    def _restore_for(self, target: int) -> int:
        candidates = [idx for idx in self._checkpoints.keys() if idx <= target]
        if candidates:
            idx = max(candidates)
            self.state = self._copy_state(self._checkpoints[idx])
            self.current_index = idx
            self._checkpoints.move_to_end(idx)
            return idx + 1
        self.state = ReplayState.empty(self.reader.height, self.reader.width)
        self.current_index = -1
        return 0

    def seek(self, target_index: int) -> ReplayState:
        if self.reader.total_records <= 0:
            raise ValueError("There are no experiment records to display.")
        target = max(0, min(int(target_index), self.reader.total_records - 1))
        if target < self.current_index:
            start = self._restore_for(target)
        else:
            start = self.current_index + 1
        for index in range(start, target + 1):
            record = self.reader.read_step(index)
            self._apply_record(index, record)
            self._remember_checkpoint(index)
        return self.state

    def refresh(self) -> int:
        added = self.reader.refresh_index()
        return added
