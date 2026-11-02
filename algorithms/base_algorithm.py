"""Common interface for isolated exploration strategies."""

from __future__ import annotations

from abc import ABC, abstractmethod

from simulation.records import Action, AgentObservation


class BaseAlgorithm(ABC):
    """A strategy receives one immutable private observation snapshot only."""

    name = "base_algorithm"

    def reset(self, seed: int | None = None) -> None:
        """Reset strategy-local state before a run; override when needed."""
        return None

    def get_config(self) -> dict[str, object]:
        return {}

    @abstractmethod
    def select_action(self, observation: AgentObservation) -> Action:
        """Choose one action using only the supplied agent observation."""
        raise NotImplementedError
