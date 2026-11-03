"""Load and validate the unified JSON experiment configuration."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ExperimentConfig:
    """Thin validated wrapper around the human-editable experiment JSON."""

    data: dict[str, Any]
    source_path: Path | None = None

    @classmethod
    def load(cls, path: str | Path) -> "ExperimentConfig":
        config_path = Path(path).resolve()
        data = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Experiment configuration root must be a JSON object.")
        cls._validate(data)
        return cls(data=data, source_path=config_path)

    @staticmethod
    def _validate(data: dict[str, Any]) -> None:
        required_sections = ("experiment_name", "map", "scenario", "algorithms", "simulation", "visualization")
        missing = [key for key in required_sections if key not in data]
        if missing:
            raise ValueError(f"Experiment configuration is missing: {missing}")
        if not str(data["experiment_name"]).strip():
            raise ValueError("experiment_name cannot be empty.")
        for section in ("map", "scenario", "algorithms", "simulation", "visualization"):
            if not isinstance(data[section], dict):
                raise ValueError(f"Configuration section {section!r} must be an object.")
        if data["map"].get("source") not in {"generated", "simple_test", "movingai"}:
            raise ValueError("map.source must be generated, simple_test, or movingai.")
        max_steps = data["simulation"].get("max_steps", "2n")
        if isinstance(max_steps, str):
            if max_steps.strip().lower() != "2n":
                raise ValueError("simulation.max_steps must be '2n' or a non-negative integer.")
        elif isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 0:
            raise ValueError("simulation.max_steps must be '2n' or a non-negative integer.")
        mode = data["visualization"].get("mode", "headless")
        if mode not in {"headless", "live", "step", "gif"}:
            raise ValueError("visualization.mode must be headless, live, step, or gif.")
        for agent in ("agent_a", "agent_b"):
            spec = data["algorithms"].get(agent)
            if not isinstance(spec, dict) or not spec.get("name"):
                raise ValueError(f"algorithms.{agent}.name is required.")

    def section(self, name: str) -> dict[str, Any]:
        return dict(self.data[name])

    @property
    def experiment_name(self) -> str:
        return str(self.data["experiment_name"])
