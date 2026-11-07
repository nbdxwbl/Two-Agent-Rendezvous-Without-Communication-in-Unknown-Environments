"""Stationary baseline policy."""
from __future__ import annotations

from algorithms.base_algorithm import BaseAlgorithm
from simulation.records import Action, AgentObservation


class WaitPolicy(BaseAlgorithm):
    """Never moves; useful as a stationary rendezvous baseline."""

    name = "wait"
    VERSION = "1.0"

    def get_config(self) -> dict[str, object]:
        return {
            "version": self.VERSION,
            "policy": "stationary",
            "action": Action.WAIT.value,
            "information_scope": "no_environment_information_required",
        }

    def select_action(self, observation: AgentObservation) -> Action:
        return Action.WAIT
