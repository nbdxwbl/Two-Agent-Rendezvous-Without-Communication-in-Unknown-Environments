"""Dual-agent simulation components and initial-position validation."""

from simulation.agent import Agent
from simulation.environment import Environment
from simulation.position_validator import (
    PositionValidationError,
    sample_start_positions,
    validate_position,
    validate_start_positions,
)
from simulation.records import (
    Action,
    ActionOutcome,
    AgentObservation,
    CellState,
    LocalObservation,
    SimulationStatus,
    SimulationSummary,
    StepRecord,
)
from simulation.simulator import Simulator
from simulation.recorder import SimulationRecorder

__all__ = [
    "Action",
    "ActionOutcome",
    "Agent",
    "AgentObservation",
    "CellState",
    "Environment",
    "LocalObservation",
    "PositionValidationError",
    "SimulationRecorder",
    "SimulationStatus",
    "SimulationSummary",
    "Simulator",
    "StepRecord",
    "sample_start_positions",
    "validate_position",
    "validate_start_positions",
]
