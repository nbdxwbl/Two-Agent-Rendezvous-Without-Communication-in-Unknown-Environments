"""Load and validate the single-source experiment configuration."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from algorithms.names import canonical_algorithm_name, supported_algorithm_names


_ALLOWED_MAP_SOURCES = {"generated", "simple_test", "movingai"}
_ALLOWED_ALGORITHMS = supported_algorithm_names()
_ALLOWED_HEADINGS = {"up", "right", "down", "left"}


@dataclass(frozen=True)
class ExperimentConfig:
    """Validated wrapper around a human-editable JSON experiment profile."""

    data: dict[str, Any]
    source_path: Path | None = None

    @classmethod
    def load(cls, path: str | Path) -> "ExperimentConfig":
        config_path = Path(path).resolve()
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Invalid JSON in experiment config {config_path}: {exc}"
            ) from exc
        if not isinstance(data, dict):
            raise ValueError("Experiment configuration root must be a JSON object.")
        cls._validate(data)
        return cls(data=data, source_path=config_path)

    @staticmethod
    def _validate(data: dict[str, Any]) -> None:
        required = (
            "experiment_name", "map", "scenario", "algorithms", "simulation",
        )
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError(f"Experiment configuration is missing sections: {missing}")
        if not isinstance(data["experiment_name"], str) or not data["experiment_name"].strip():
            raise ValueError("experiment_name must be a non-empty string.")
        for section in required[1:]:
            if not isinstance(data[section], dict):
                raise ValueError(f"Configuration section {section!r} must be an object.")
        for section in ("visualization", "recording", "output"):
            if section in data and not isinstance(data[section], dict):
                raise ValueError(f"Configuration section {section!r} must be an object.")

        map_cfg = data["map"]
        source = map_cfg.get("source")
        if source not in _ALLOWED_MAP_SOURCES:
            raise ValueError(f"map.source must be one of {sorted(_ALLOWED_MAP_SOURCES)}.")
        if source == "generated":
            for key in ("width", "height", "obstacle_ratio"):
                if key not in map_cfg:
                    raise ValueError(f"map.{key} is required when map.source='generated'.")
            if int(map_cfg["width"]) <= 0 or int(map_cfg["height"]) <= 0:
                raise ValueError("Generated map width and height must be positive.")
            ratio = float(map_cfg["obstacle_ratio"])
            if not 0.0 <= ratio < 1.0:
                raise ValueError("map.obstacle_ratio must be in [0, 1).")
        elif not map_cfg.get("map_name"):
            raise ValueError(f"map.map_name is required when map.source={source!r}.")
        if source == "simple_test" and not map_cfg.get("category"):
            raise ValueError("map.category is required for simple_test maps.")

        scenario = data["scenario"]
        if int(scenario.get("connectivity", 4)) != 4:
            raise ValueError("The current rendezvous model supports four-neighbor connectivity only.")
        start_a = scenario.get("agent_a_start")
        start_b = scenario.get("agent_b_start")
        if (start_a is None) != (start_b is None):
            raise ValueError("Set both scenario.agent_a_start and agent_b_start, or leave both null.")
        if start_a is not None:
            for field, position in (("agent_a_start", start_a), ("agent_b_start", start_b)):
                if not isinstance(position, (list, tuple)) or len(position) != 2:
                    raise ValueError(f"scenario.{field} must be a two-value coordinate.")
                if any(isinstance(value, bool) or not isinstance(value, int) for value in position):
                    raise ValueError(f"scenario.{field} coordinates must be integers.")
        seed = scenario.get("start_seed", 2026)
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or seed < 0):
            raise ValueError("scenario.start_seed must be a non-negative integer or null.")

        algorithms = data["algorithms"]
        for agent in ("agent_a", "agent_b"):
            spec = algorithms.get(agent)
            if not isinstance(spec, dict) or not spec.get("name"):
                raise ValueError(f"algorithms.{agent}.name is required.")
            name = str(spec["name"]).lower()
            if name not in _ALLOWED_ALGORITHMS:
                raise ValueError(f"Unsupported algorithms.{agent}.name: {name!r}.")
            heading = str(spec.get("initial_heading", "up")).lower()
            if heading not in _ALLOWED_HEADINGS:
                raise ValueError(f"algorithms.{agent}.initial_heading must be one of {sorted(_ALLOWED_HEADINGS)}.")
            canonical_name = canonical_algorithm_name(name)
            if canonical_name in {
                "bfs", "dfs", "greedy", "info", "lat", "short_dfs", "cut_dfs", "edge",
                "explore_edge", "away",
            }:
                handedness = spec.get("handedness")
                if handedness is not None and handedness not in {"left", "right"}:
                    raise ValueError(f"algorithms.{agent}.handedness must be 'left' or 'right'.")
            if canonical_name == "lat":
                for field, default in (
                    ("lookahead", 3),
                    ("beam_width", 16),
                    ("candidate_limit", 12),
                ):
                    value = spec.get(field, default)
                    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                        raise ValueError(
                            f"algorithms.{agent}.{field} must be a positive integer."
                        )
            if canonical_name == "demo" and str(spec.get("action", "")).lower() not in {"up", "right", "down", "left", "wait"}:
                raise ValueError(f"algorithms.{agent}.action must be up, right, down, left, or wait for demo.")
        god_a = canonical_algorithm_name(str(algorithms["agent_a"]["name"])) == "god"
        god_b = canonical_algorithm_name(str(algorithms["agent_b"]["name"])) == "god"
        if god_a != god_b:
            raise ValueError(
                "GOD BFS is a centralized paired oracle: both agents must use god, "
                "or neither agent may use it."
            )

        simulation = data["simulation"]
        max_steps = simulation.get("max_steps", "2n")
        if isinstance(max_steps, str):
            if max_steps.strip().lower() != "2n":
                raise ValueError("simulation.max_steps must be '2n' or a non-negative integer.")
        elif isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 0:
            raise ValueError("simulation.max_steps must be '2n' or a non-negative integer.")
        algorithm_seed = simulation.get("algorithm_seed")
        if algorithm_seed is not None and (
            isinstance(algorithm_seed, bool)
            or not isinstance(algorithm_seed, int)
            or algorithm_seed < 0
        ):
            raise ValueError("simulation.algorithm_seed must be a non-negative integer or null.")

        visualization = data.get("visualization", {})
        if visualization.get("mode", "headless") not in {"headless", "live", "step"}:
            raise ValueError("visualization.mode must be headless, live, or step; GIF export was removed.")
        interval = visualization.get("interval_ms", 180)
        if isinstance(interval, bool) or not isinstance(interval, int) or interval < 0:
            raise ValueError("visualization.interval_ms must be a non-negative integer.")

        flush_every = data.get("recording", {}).get("flush_every_steps", 256)
        if isinstance(flush_every, bool) or not isinstance(flush_every, int) or flush_every <= 0:
            raise ValueError("recording.flush_every_steps must be a positive integer.")
        root_dir = data.get("output", {}).get("root_dir", "results/experiments")
        if not isinstance(root_dir, str) or not root_dir.strip():
            raise ValueError("output.root_dir must be a non-empty path string.")

    def section(self, name: str) -> dict[str, Any]:
        defaults = {
            "visualization": {"mode": "headless", "interval_ms": 180},
            "recording": {"flush_every_steps": 256},
            "output": {"root_dir": "results/experiments"},
        }
        return dict(self.data.get(name, defaults.get(name, {})))

    @property
    def experiment_name(self) -> str:
        return str(self.data["experiment_name"])
