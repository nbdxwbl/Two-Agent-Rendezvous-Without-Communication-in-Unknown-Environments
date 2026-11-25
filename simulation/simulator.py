"""Synchronous dual-agent simulation engine."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import time
from numbers import Integral
from typing import Any, Callable

from maps.base_map import Position
from maps.grid_map import GridMap
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.movement import normalize_action, resolve_joint_actions
from simulation.records import (
    Action,
    LocalObservation,
    SimulationStatus,
    SimulationSummary,
    StepRecord,
)
from simulation.rendezvous import check_rendezvous, manhattan_distance
from algorithms.names import algorithm_result_label
from simulation.position_validator import validate_start_positions


StepCallback = Callable[["Simulator", StepRecord], None]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _map_fingerprint(grid_map: GridMap) -> str:
    return grid_map.fingerprint


def _algorithm_name(algorithm: Any) -> str:
    value = getattr(algorithm, "name", None)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return algorithm.__class__.__name__


def _component_cells(grid_map: GridMap, start: Position) -> set[Position]:
    """Return one true four-connected free-cell component."""
    pending = [start]
    visited = {start}
    while pending:
        current = pending.pop()
        for neighbor in grid_map.free_neighbors(current, connectivity=4):
            if neighbor not in visited:
                visited.add(neighbor)
                pending.append(neighbor)
    return visited


def _component_size(grid_map: GridMap, start: Position) -> int:
    """Return the true four-connected free-cell component size."""
    return grid_map.component_info(start, 4)[1]


class Simulator:
    """Run two independent policies against one hidden ground-truth map.

    Each policy receives an immutable AgentObservation containing only that
    agent's own position, local observation, and private memory. The simulator
    collects both actions before resolving either action, which implements
    synchronous decision and execution semantics.
    """

    _agent_class = Agent

    MODEL_VERSION = "1.4"

    @staticmethod
    def _component_size(grid_map: GridMap, start: Position) -> int:
        return _component_size(grid_map, start)

    def __init__(
        self,
        grid_map: GridMap,
        start_a: Position,
        start_b: Position,
        algorithm_a: Any,
        algorithm_b: Any,
        *,
        max_steps: int | str = "2n",
        map_source: str = "unknown",
        map_id: str | None = None,
        scenario_id: str | None = None,
        experiment_name: str | None = None,
        algorithm_seed: int | None = None,
        scenario_metadata: dict[str, Any] | None = None,
        recorder: Any | None = None,
        retain_history: bool = True,
        _validated_map_fingerprint: str | None = None,
    ) -> None:
        if isinstance(max_steps, str):
            if max_steps.strip().lower() != "2n":
                raise ValueError("max_steps string must be '2n'; otherwise provide a non-negative integer.")
            dynamic_step_limit = True
        else:
            if isinstance(max_steps, bool) or not isinstance(max_steps, Integral) or max_steps < 0:
                raise ValueError("max_steps must be '2n' or a non-negative integer.")
            dynamic_step_limit = False
        if algorithm_seed is not None and (
            isinstance(algorithm_seed, bool)
            or not isinstance(algorithm_seed, Integral)
            or algorithm_seed < 0
        ):
            raise ValueError("algorithm_seed must be a non-negative integer or None.")
        if algorithm_a is None or algorithm_b is None:
            raise ValueError("Both algorithm_a and algorithm_b must be provided.")
        if algorithm_a is algorithm_b:
            raise ValueError(
                "Use two separate strategy instances so their internal states cannot be shared."
            )

        validate_start_positions(
            grid_map,
            start_a,
            start_b,
            require_distinct=False,
            require_same_component=False,
            connectivity=4,
        )

        # A bytes-backed registry snapshot is safe to share. All other inputs
        # are copied once into immutable bytes, preserving the simulator's
        # static-world guarantee even if a caller toggles NumPy WRITEABLE flags.
        if grid_map.has_immutable_storage:
            self.grid_map = grid_map.shared_immutable_view()
        else:
            self.grid_map = grid_map.immutable_copy()
        self.map_fingerprint = (
            _validated_map_fingerprint
            if _validated_map_fingerprint is not None
            else _map_fingerprint(self.grid_map)
        )
        self.environment = Environment(
            self.grid_map,
            map_source=map_source,
            map_id=map_id,
        )
        self.start_a = (int(start_a[0]), int(start_a[1]))
        self.start_b = (int(start_b[0]), int(start_b[1]))
        self.algorithm_a = algorithm_a
        self.algorithm_b = algorithm_b
        # The simulator map is immutable from this point onward. Its compact
        # component labels are cached on the GridMap and can be shared by later
        # simulations using the same registry-backed map.
        label_a, self.component_size_a = self.grid_map.component_info(self.start_a, 4)
        label_b, self.component_size_b = self.grid_map.component_info(self.start_b, 4)
        self.same_start_component = label_a != 0 and label_a == label_b
        self.common_component_size = self.component_size_a if self.same_start_component else None
        self.step_limit_rule = "2n" if dynamic_step_limit else "fixed"
        if dynamic_step_limit:
            # The environment may inspect the ground-truth component size for
            # termination control. This value is never included in AgentObservation.
            self.max_steps = 2 * self.common_component_size if self.common_component_size is not None else 0
        else:
            self.max_steps = int(max_steps)
        self.algorithm_seed = None if algorithm_seed is None else int(algorithm_seed)
        self.scenario_id = scenario_id
        self.experiment_name = experiment_name or map_id or "unnamed_experiment"
        self.scenario_metadata = dict(scenario_metadata or {})
        self.recorder = recorder
        if not isinstance(retain_history, bool):
            raise TypeError("retain_history must be a bool.")
        self.retain_history = retain_history

        self.agent_a: Agent | None = None
        self.agent_b: Agent | None = None
        self.status = SimulationStatus.RUNNING
        self.step_count = 0
        self.step_records: list[StepRecord] = []
        self._initial_record: StepRecord | None = None
        self.initial_distance = manhattan_distance(self.start_a, self.start_b)
        self.started_at: str | None = None
        self.finished_at: str | None = None
        self._start_monotonic: float | None = None
        self._elapsed_seconds = 0.0
        self._initialized = False
        self._finalized = False
        self._summary: SimulationSummary | None = None

    @classmethod
    def from_scenario(
        cls,
        grid_map: GridMap,
        scenario: Any,
        algorithm_a: Any,
        algorithm_b: Any,
        *,
        verified_map_fingerprint: str | None = None,
        **kwargs: Any,
    ) -> "Simulator":
        """Create a simulator from a saved ExperimentScenario.

        The map dimensions and normalized SHA-256 fingerprint are checked so
        that a scenario cannot accidentally be run against changed map data.
        """
        if scenario.map_width != grid_map.width or scenario.map_height != grid_map.height:
            raise ValueError("Scenario dimensions do not match the supplied map.")
        if scenario.connectivity != 4:
            raise ValueError("The V1.0 rendezvous model requires four-connected scenarios.")
        current_fingerprint = (
            verified_map_fingerprint
            if verified_map_fingerprint is not None
            else _map_fingerprint(grid_map)
        )
        if scenario.map_fingerprint != current_fingerprint:
            raise ValueError("Scenario map fingerprint does not match the supplied map.")

        return cls(
            grid_map,
            scenario.agent_a_start,
            scenario.agent_b_start,
            algorithm_a,
            algorithm_b,
            map_source=scenario.map_source,
            map_id=scenario.map_id,
            scenario_id=scenario.scenario_id,
            scenario_metadata=scenario.to_dict(),
            _validated_map_fingerprint=current_fingerprint,
            **kwargs,
        )

    @property
    def is_terminal(self) -> bool:
        return self.status.is_terminal

    @property
    def current_distance(self) -> int:
        if self.agent_a is None or self.agent_b is None:
            return self.initial_distance
        return manhattan_distance(self.agent_a.position, self.agent_b.position)

    @staticmethod
    def _algorithm_config(algorithm: Any) -> dict[str, Any]:
        getter = getattr(algorithm, "get_config", None)
        if not callable(getter):
            return {}
        config = getter()
        payload = dict(config) if isinstance(config, dict) else {"value": repr(config)}
        try:
            json.dumps(payload, allow_nan=False)
        except (TypeError, ValueError):
            return {"repr": repr(payload)}
        return payload

    def _run_metadata(self) -> dict[str, Any]:
        seed_a = self.algorithm_seed
        seed_b = None if self.algorithm_seed is None else self.algorithm_seed + 1
        metadata = {
            "model_version": self.MODEL_VERSION,
            "experiment_name": self.experiment_name,
            "map_source": self.environment.map_source,
            "map_id": self.environment.map_id,
            "map_fingerprint": self.map_fingerprint,
            "map_width": self.grid_map.width,
            "map_height": self.grid_map.height,
            "map_free_cells": self.grid_map.free_cell_count,
            "scenario_id": self.scenario_id,
            "scenario": self.scenario_metadata,
            "agent_a_start": list(self.start_a),
            "agent_b_start": list(self.start_b),
            "initial_distance": self.initial_distance,
            "algorithm_a": algorithm_result_label(
                _algorithm_name(self.algorithm_a), self._algorithm_config(self.algorithm_a).get("handedness")
            ),
            "algorithm_b": algorithm_result_label(
                _algorithm_name(self.algorithm_b), self._algorithm_config(self.algorithm_b).get("handedness")
            ),
            "algorithm_seed": self.algorithm_seed,
            "agent_a_algorithm_seed": seed_a,
            "agent_b_algorithm_seed": seed_b,
            "algorithm_a_config": self._algorithm_config(self.algorithm_a),
            "algorithm_b_config": self._algorithm_config(self.algorithm_b),
            "max_steps": self.max_steps,
            "step_limit_rule": self.step_limit_rule,
            "component_size_a": self.component_size_a,
            "component_size_b": self.component_size_b,
            "common_component_size_n": self.common_component_size,
            "model_assumptions": {
                "movement": "four-neighbor",
                "observation": "center plus orthogonal neighbors (five cells)",
                "boundary_observable": True,
                "obstacles_observable": True,
                "decision_execution": "synchronous",
                "rendezvous": "same cell, orthogonal neighbor, or clear diagonal (both side cells traversable)",
                "communication": False,
            },
        }
        metadata["experiment_conditions"] = {
            key: metadata[key]
            for key in (
                "model_version", "map_source", "map_id", "map_fingerprint",
                "map_width", "map_height", "scenario", "agent_a_start",
                "agent_b_start", "algorithm_a", "algorithm_b", "algorithm_seed",
                "agent_a_algorithm_seed", "agent_b_algorithm_seed",
                "algorithm_a_config", "algorithm_b_config", "max_steps",
                "step_limit_rule", "component_size_a", "component_size_b",
                "common_component_size_n", "model_assumptions",
            )
        }
        return metadata

    def _reset_algorithms(self) -> None:
        seed_a = self.algorithm_seed
        seed_b = None if self.algorithm_seed is None else self.algorithm_seed + 1
        for algorithm, seed in ((self.algorithm_a, seed_a), (self.algorithm_b, seed_b)):
            reset = getattr(algorithm, "reset", None)
            if callable(reset):
                reset(seed=seed)

    def initialize(self) -> StepRecord:
        """Initialize private memories and create the step-zero record."""
        if self._initialized:
            assert self._initial_record is not None
            return self._initial_record

        self._start_monotonic = time.perf_counter()
        self.started_at = _utc_now()
        self._reset_algorithms()

        self.agent_a = self._agent_class("A", self.start_a, retain_history=self.retain_history)
        self.agent_b = self._agent_class("B", self.start_b, retain_history=self.retain_history)

        if self._agent_class is Agent:
            self.agent_a._static_terrain = self.agent_b._static_terrain = True

        observation_a = self.environment.observe(
            self.agent_a.position, observer_id="A", step=0
        )
        observation_b = self.environment.observe(
            self.agent_b.position, observer_id="B", step=0
        )
        self.agent_a.update_observation(observation_a)
        self.agent_b.update_observation(observation_b)

        initial_rendezvous = check_rendezvous(
            self.agent_a.position, self.agent_b.position, self.environment
        )
        if initial_rendezvous is not None:
            self.status = initial_rendezvous
        elif not self.same_start_component:
            self.status = SimulationStatus.UNREACHABLE
        elif self.max_steps <= 0:
            self.status = SimulationStatus.TIMEOUT
        else:
            self.status = SimulationStatus.RUNNING

        if self.recorder is not None:
            self.recorder.start(self.grid_map, self._run_metadata())

        initial_record = StepRecord(
            step=0,
            position_a_before=self.start_a,
            position_b_before=self.start_b,
            action_a=None,
            action_b=None,
            result_a=None,
            result_b=None,
            position_a_after=self.start_a,
            position_b_after=self.start_b,
            observation_a_before=observation_a,
            observation_b_before=observation_b,
            observation_a_after=observation_a,
            observation_b_after=observation_b,
            manhattan_distance=self.initial_distance,
            status=self.status,
            event=self._status_event(self.status, initial=True),
        )
        self._initial_record = initial_record
        if self.retain_history:
            self.step_records.append(initial_record)
        if self.recorder is not None:
            self.recorder.record_step(initial_record)

        self._initialized = True
        if self.status.is_terminal:
            self._finalize()
        return initial_record

    @staticmethod
    def _status_event(status: SimulationStatus, *, initial: bool = False) -> str | None:
        prefix = "initial_" if initial else ""
        mapping = {
            SimulationStatus.SUCCESS_SAME_CELL: "same_cell_rendezvous",
            SimulationStatus.SUCCESS_ADJACENT: "adjacent_rendezvous",
            SimulationStatus.SUCCESS_DIAGONAL: "diagonal_rendezvous",
            SimulationStatus.UNREACHABLE: "unreachable_components",
            SimulationStatus.TIMEOUT: "step_limit_reached",
        }
        event = mapping.get(status)
        return f"{prefix}{event}" if event else None

    @staticmethod
    def _select_action(algorithm: Any, observation: Any) -> Action:
        selector = getattr(algorithm, "select_action", None)
        if callable(selector):
            selected = selector(observation)
        elif callable(algorithm):
            selected = algorithm(observation)
        else:
            raise TypeError(
                "An algorithm must implement select_action(observation) or be callable."
            )
        return normalize_action(selected)

    def _step_impl(self, *, build_record: bool) -> StepRecord | None:
        """Advance one joint step, optionally omitting an unused StepRecord.

        Public ``step()`` always builds and returns its record. ``run()`` may
        use the no-record branch only when history, a recorder, and callbacks
        are all disabled; policy inputs, movement resolution, observations,
        counters, rendezvous checks, and terminal conditions remain identical.
        """
        if not self._initialized:
            self.initialize()
        if self.status.is_terminal:
            return None

        assert self.agent_a is not None and self.agent_b is not None
        before_a = self.agent_a.position
        before_b = self.agent_b.position
        observation_a_before = self.agent_a.latest_observation
        observation_b_before = self.agent_b.latest_observation
        assert observation_a_before is not None and observation_b_before is not None

        # Both immutable decision snapshots are created before either policy runs.
        decision_a = self.agent_a.decision_view(self.step_count)
        decision_b = self.agent_b.decision_view(self.step_count)
        action_a = self._select_action(self.algorithm_a, decision_a)
        action_b = self._select_action(self.algorithm_b, decision_b)

        # Resolve both against the same pre-step positions, then update both agents.
        result_a, result_b = resolve_joint_actions(
            self.environment, before_a, action_a, before_b, action_b
        )
        self.agent_a.apply_action_result(result_a)
        self.agent_b.apply_action_result(result_b)

        next_step = self.step_count + 1
        observation_a_after = self.environment.observe(
            self.agent_a.position, observer_id="A", step=next_step
        )
        observation_b_after = self.environment.observe(
            self.agent_b.position, observer_id="B", step=next_step
        )
        self.agent_a.update_observation(observation_a_after)
        self.agent_b.update_observation(observation_b_after)

        self.step_count = next_step
        # Initial static connectivity is checked once in initialize(). Since the
        # map is static and legal moves stay within a connected component, it
        # cannot change during this run. Only rendezvous and timeout need checks here.
        rendezvous_status = check_rendezvous(
            self.agent_a.position, self.agent_b.position, self.environment
        )
        if rendezvous_status is not None:
            self.status = rendezvous_status
        elif self.step_count >= self.max_steps:
            self.status = SimulationStatus.TIMEOUT
        else:
            self.status = SimulationStatus.RUNNING

        need_record = build_record or self.retain_history or self.recorder is not None
        if not need_record:
            if self.status.is_terminal:
                self._finalize()
            return None

        event = self._status_event(self.status)
        if event is None and result_a.target == result_b.target:
            if result_a.final_position == result_b.final_position:
                event = "shared_target_cell"

        record = StepRecord(
            step=self.step_count,
            position_a_before=before_a,
            position_b_before=before_b,
            action_a=action_a,
            action_b=action_b,
            result_a=result_a,
            result_b=result_b,
            position_a_after=self.agent_a.position,
            position_b_after=self.agent_b.position,
            observation_a_before=observation_a_before,
            observation_b_before=observation_b_before,
            observation_a_after=observation_a_after,
            observation_b_after=observation_b_after,
            manhattan_distance=manhattan_distance(
                self.agent_a.position, self.agent_b.position
            ),
            status=self.status,
            event=event,
        )
        if self.retain_history:
            self.step_records.append(record)
        if self.recorder is not None:
            self.recorder.record_step(record)

        if self.status.is_terminal:
            self._finalize()
        return record

    def step(self) -> StepRecord | None:
        """Execute one synchronous joint-action time step.

        Returns None when the simulation is already terminal. Calling step()
        before initialize() initializes the simulation automatically.
        """
        return self._step_impl(build_record=True)

    def run(self, *, on_step: StepCallback | None = None) -> SimulationSummary:
        """Run until success, static unreachability, or the configured step limit.

        The callback receives (simulator, step_record), including step zero.
        Use initialize() and step() directly for manual single-step debugging.
        """
        was_initialized = self._initialized
        initial_record = self.initialize()
        if on_step is not None and not was_initialized:
            on_step(self, initial_record)

        summary_only_fast_path = (
            not self.retain_history and self.recorder is None and on_step is None
        )
        while not self.status.is_terminal:
            if summary_only_fast_path:
                self._step_impl(build_record=False)
            else:
                record = self.step()
                if record is not None and on_step is not None:
                    on_step(self, record)

        self._finalize()
        assert self._summary is not None
        return self._summary

    def iter_history(self):
        """Iterate retained records; use the recorder's JSONL when not retained."""
        if not self.retain_history:
            raise RuntimeError(
                "In-memory history retention is disabled. Read steps.jsonl from the recorder output."
            )
        return iter(tuple(self.step_records))

    def summary(self) -> SimulationSummary:
        if not self._initialized:
            raise RuntimeError("Initialize or run the simulator before requesting a summary.")
        if self._summary is not None:
            return self._summary
        assert self.agent_a is not None and self.agent_b is not None
        elapsed = (
            time.perf_counter() - self._start_monotonic
            if self._start_monotonic is not None else 0.0
        )
        now = _utc_now()
        free_cells = self.grid_map.free_cell_count
        return SimulationSummary(
            status=self.status,
            success=self.status.is_success,
            steps=self.step_count,
            max_steps=self.max_steps,
            initial_distance=self.initial_distance,
            final_distance=manhattan_distance(
                self.agent_a.position, self.agent_b.position
            ),
            map_width=self.grid_map.width,
            map_height=self.grid_map.height,
            map_free_cells=free_cells,
            elapsed_seconds=elapsed,
            started_at=self.started_at or now,
            finished_at=self.finished_at or now,
            agent_a=self.agent_a.statistics(free_cells),
            agent_b=self.agent_b.statistics(free_cells),
        )

    def _finalize(self) -> None:
        if self._finalized or not self._initialized:
            return
        assert self.agent_a is not None and self.agent_b is not None
        self._elapsed_seconds = (
            time.perf_counter() - self._start_monotonic
            if self._start_monotonic is not None else 0.0
        )
        self.finished_at = _utc_now()
        free_cells = self.grid_map.free_cell_count
        self._summary = SimulationSummary(
            status=self.status,
            success=self.status.is_success,
            steps=self.step_count,
            max_steps=self.max_steps,
            initial_distance=self.initial_distance,
            final_distance=manhattan_distance(
                self.agent_a.position, self.agent_b.position
            ),
            map_width=self.grid_map.width,
            map_height=self.grid_map.height,
            map_free_cells=free_cells,
            elapsed_seconds=self._elapsed_seconds,
            started_at=self.started_at or self.finished_at,
            finished_at=self.finished_at,
            agent_a=self.agent_a.statistics(free_cells),
            agent_b=self.agent_b.statistics(free_cells),
        )
        if self.recorder is not None:
            self.recorder.finalize(
                self._summary,
                self.step_records,
                metadata_updates={
                    "algorithm_a_runtime_config": self._algorithm_config(self.algorithm_a),
                    "algorithm_b_runtime_config": self._algorithm_config(self.algorithm_b),
                },
            )
        self._finalized = True
