"""Uniform random-walk baseline using only an agent's private known map.

At each decision, choose uniformly from the orthogonally adjacent cells
currently known to be free. Revisiting cells is allowed. If no known-free
neighbor exists, wait for one time step. The policy never reads the true map,
the other agent, or any simulator/environment object.
"""

from __future__ import annotations

import random

from algorithms.base_algorithm import BaseAlgorithm
from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState


_ACTION_DELTAS: tuple[tuple[Action, tuple[int, int]], ...] = (
    (Action.UP, (0, -1)),
    (Action.DOWN, (0, 1)),
    (Action.LEFT, (-1, 0)),
    (Action.RIGHT, (1, 0)),
)


class RandomWalkPolicy(BaseAlgorithm):
    """Memoryless uniform random walk over currently known-free neighbors.

    The policy deliberately does not avoid revisits or immediate backtracking;
    this keeps it a simple baseline rather than a memory-guided exploration
    method. Each agent must use its own policy instance. ``Simulator`` assigns
    separate deterministic seeds to A and B (base seed and base seed + 1).
    """

    name = "random_walk"
    VERSION = "1.0"

    def __init__(self) -> None:
        self._rng = random.Random()

    def reset(self, seed: int | None = None) -> None:
        """Reset the private random generator for a new reproducible run."""
        self._rng = random.Random(seed)

    def get_config(self) -> dict[str, object]:
        return {
            "version": self.VERSION,
            "neighbor_selection": "uniform",
            "candidate_cells": "known_free_orthogonal_neighbors",
            "revisit_policy": "allowed",
            "fallback_action": Action.WAIT.value,
        }

    @staticmethod
    def _candidate_actions(observation: AgentObservation) -> list[Action]:
        known_map = observation.known_map
        x, y = observation.position
        candidates: list[Action] = []
        for action, (dx, dy) in _ACTION_DELTAS:
            target: Position = (x + dx, y + dy)
            if known_map.get(target) is CellState.FREE:
                candidates.append(action)
        return candidates

    def select_action(self, observation: AgentObservation) -> Action:
        """Select one known-free adjacent move uniformly at random."""
        candidates = self._candidate_actions(observation)
        if not candidates:
            return Action.WAIT
        return self._rng.choice(candidates)
