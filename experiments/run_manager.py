"""Structured experiment-result storage and fast searchable indexing.

Result layout:
    <root>/<algorithm_pair>/<heading_pair>/<map_id>/<experiment_name>/<run_id>/

Every execution gets a unique run directory, including repeated runs with
identical scientific conditions. This prevents a repeated seed/configuration
from silently overwriting an earlier result.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
from typing import Any, Iterator

from algorithms.names import algorithm_result_label


EXPERIMENT_SCHEMA_VERSION = 5
_INDEX_JSON_NAME = "experiment_index.json"
_INDEX_CSV_NAME = "experiment_index.csv"
_INDEX_FIELDS = [
    "run_id",
    "experiment_name",
    "algorithm_pair",
    "heading_pair",
    "agent_a_heading",
    "agent_b_heading",
    "algorithm_a",
    "algorithm_b",
    "algorithm_a_config",
    "algorithm_b_config",
    "algorithm_seed",
    "agent_a_algorithm_seed",
    "agent_b_algorithm_seed",
    "map_source",
    "map_id",
    "map_fingerprint",
    "map_width",
    "map_height",
    "map_free_cells",
    "scenario_id",
    "agent_a_start",
    "agent_b_start",
    "initial_distance",
    "final_distance",
    "step_limit_rule",
    "max_steps",
    "status",
    "success",
    "steps",
    "steps_written",
    "elapsed_seconds",
    "agent_a_move_count",
    "agent_b_move_count",
    "agent_a_wait_count",
    "agent_b_wait_count",
    "agent_a_blocked_action_count",
    "agent_b_blocked_action_count",
    "agent_a_unique_visited_cells",
    "agent_b_unique_visited_cells",
    "agent_a_visited_cell_ratio",
    "agent_b_visited_cell_ratio",
    "condition_fingerprint",
    "created_at",
    "finished_at",
    "relative_path",
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _timestamp_component() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")


def _safe_component(value: Any, fallback: str = "unknown", max_length: int = 80) -> str:
    cleaned = re.sub(r"[^\w.-]+", "-", str(value or "").strip(), flags=re.UNICODE)
    cleaned = re.sub(r"-+", "-", cleaned).strip("-.")
    return (cleaned or fallback)[:max_length]


def _canonical_json(payload: Any) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def calculate_condition_fingerprint(conditions: dict[str, Any]) -> str:
    """Return a stable SHA-256 key for the scientific conditions of a run."""
    return hashlib.sha256(_canonical_json(conditions).encode("utf-8")).hexdigest()


def _algorithm_label(name: Any, config: Any) -> str:
    handedness = config.get("handedness") if isinstance(config, dict) else None
    return _safe_component(algorithm_result_label(str(name or "unknown"), handedness))


def _initial_heading(config: Any) -> str:
    """Return the configured compass heading, defaulting like ExperimentConfig."""
    value = config.get("initial_heading", "up") if isinstance(config, dict) else "up"
    return _safe_component(str(value or "up").strip().lower(), "up", max_length=16)


class SimulationRunManager:
    """Create unique run folders and maintain a compact index for retrieval."""

    def __init__(self, root_directory: str | Path):
        self.root_directory = Path(root_directory)

    @property
    def index_json_path(self) -> Path:
        return self.root_directory / _INDEX_JSON_NAME

    @property
    def index_csv_path(self) -> Path:
        return self.root_directory / _INDEX_CSV_NAME

    @staticmethod
    def _atomic_write_text(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)

    @staticmethod
    def _write_json(path: Path, payload: dict[str, Any]) -> None:
        content = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        SimulationRunManager._atomic_write_text(path, content)

    @staticmethod
    def _default_conditions(metadata: dict[str, Any]) -> dict[str, Any]:
        keys = (
            "model_version", "map_source", "map_id", "map_fingerprint",
            "map_width", "map_height", "scenario", "scenario_id",
            "agent_a_start", "agent_b_start", "algorithm_a", "algorithm_b",
            "algorithm_seed", "agent_a_algorithm_seed", "agent_b_algorithm_seed",
            "algorithm_a_config", "algorithm_b_config", "max_steps",
            "step_limit_rule", "model_assumptions",
        )
        return {key: metadata.get(key) for key in keys if key in metadata}

    def create_run(self, metadata: dict[str, Any]) -> Path:
        """Create a unique run directory without replacing earlier executions."""
        self.root_directory.mkdir(parents=True, exist_ok=True)
        payload = dict(metadata)
        experiment_name = _safe_component(
            payload.get("experiment_name") or payload.get("map_id") or "unnamed_experiment",
            "unnamed_experiment",
        )
        map_id = _safe_component(payload.get("map_id"), "unknown_map")
        algorithm_a = _algorithm_label(
            payload.get("algorithm_a"), payload.get("algorithm_a_config")
        )
        algorithm_b = _algorithm_label(
            payload.get("algorithm_b"), payload.get("algorithm_b_config")
        )
        algorithm_pair = _safe_component(f"{algorithm_a}__{algorithm_b}")
        heading_a = _initial_heading(payload.get("algorithm_a_config"))
        heading_b = _initial_heading(payload.get("algorithm_b_config"))
        heading_pair = _safe_component(f"{heading_a}_{heading_b}", "up_up")

        conditions = payload.get("experiment_conditions")
        if not isinstance(conditions, dict) or not conditions:
            conditions = self._default_conditions(payload)
        fingerprint = calculate_condition_fingerprint(conditions)

        seed = payload.get("algorithm_seed")
        seed_label = f"_seed{seed}" if seed is not None else "_noseed"
        run_id = f"run_{_timestamp_component()}{seed_label}_{secrets.token_hex(3)}"
        result_directory = (
            self.root_directory / algorithm_pair / heading_pair / map_id / experiment_name / run_id
        )
        result_directory.mkdir(parents=True, exist_ok=False)

        payload.update({
            "experiment_schema_version": EXPERIMENT_SCHEMA_VERSION,
            "run_id": run_id,
            "experiment_name": experiment_name,
            "algorithm_pair": algorithm_pair,
            "heading_pair": heading_pair,
            "agent_a_heading": heading_a,
            "agent_b_heading": heading_b,
            "condition_fingerprint": fingerprint,
            "experiment_conditions": conditions,
            "status": "running",
            "success": None,
            "steps": 0,
            "steps_written": 0,
            "created_at": _utc_now(),
            "finished_at": None,
            "relative_path": result_directory.relative_to(self.root_directory).as_posix(),
        })
        self._write_json(result_directory / "experiment_metadata.json", payload)
        (result_directory / "steps.jsonl").touch()
        self._upsert_index(payload)
        return result_directory

    def update_metadata(self, result_directory: str | Path, updates: dict[str, Any]) -> Path:
        path = Path(result_directory) / "experiment_metadata.json"
        if not path.is_file():
            raise FileNotFoundError(f"Experiment metadata not found: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(updates)
        self._write_json(path, data)
        # Non-index metadata updates (file names, config snapshot, etc.) do not
        # require rebuilding the result index.
        return path

    def finalize_run(self, result_directory: str | Path, summary: dict[str, Any]) -> None:
        path = Path(result_directory) / "experiment_metadata.json"
        metadata = json.loads(path.read_text(encoding="utf-8"))
        agent_a = summary.get("agent_a", {})
        agent_b = summary.get("agent_b", {})
        metadata.update({
            "status": summary.get("status", "unknown"),
            "success": summary.get("success"),
            "steps": summary.get("steps", 0),
            "steps_written": summary.get("steps_written", summary.get("steps", 0) + 1),
            "max_steps": summary.get("max_steps"),
            "initial_distance": summary.get("initial_distance"),
            "final_distance": summary.get("final_distance"),
            "elapsed_seconds": summary.get("elapsed_seconds"),
            "agent_a_move_count": agent_a.get("move_count"),
            "agent_b_move_count": agent_b.get("move_count"),
            "agent_a_wait_count": agent_a.get("wait_count"),
            "agent_b_wait_count": agent_b.get("wait_count"),
            "agent_a_blocked_action_count": agent_a.get("blocked_action_count"),
            "agent_b_blocked_action_count": agent_b.get("blocked_action_count"),
            "agent_a_unique_visited_cells": agent_a.get("unique_visited_cells"),
            "agent_b_unique_visited_cells": agent_b.get("unique_visited_cells"),
            "agent_a_visited_cell_ratio": agent_a.get("visited_cell_ratio"),
            "agent_b_visited_cell_ratio": agent_b.get("visited_cell_ratio"),
            "finished_at": summary.get("finished_at", _utc_now()),
        })
        self._write_json(path, metadata)
        self._upsert_index(metadata)

    def mark_interrupted(
        self,
        result_directory: str | Path,
        *,
        steps_written: int,
        error: str | None = None,
    ) -> None:
        path = Path(result_directory) / "experiment_metadata.json"
        metadata = json.loads(path.read_text(encoding="utf-8"))
        metadata.update({
            "status": "interrupted",
            "success": None,
            "steps_written": int(steps_written),
            "finished_at": _utc_now(),
            "error": error,
        })
        self._write_json(path, metadata)
        self._upsert_index(metadata)

    @staticmethod
    def _index_record(metadata: dict[str, Any]) -> dict[str, Any]:
        return {field: metadata.get(field) for field in _INDEX_FIELDS}

    def _read_index_payload(self) -> dict[str, Any]:
        if not self.index_json_path.is_file():
            return {"index_schema_version": EXPERIMENT_SCHEMA_VERSION, "experiment_count": 0, "experiments": []}
        try:
            payload = json.loads(self.index_json_path.read_text(encoding="utf-8"))
            if not isinstance(payload.get("experiments"), list):
                raise ValueError("Invalid experiment index structure")
            return payload
        except (OSError, json.JSONDecodeError, ValueError, AttributeError):
            return {"index_schema_version": 0, "experiment_count": 0, "experiments": []}

    def _write_index(self, records: list[dict[str, Any]]) -> tuple[Path, Path]:
        records.sort(key=lambda item: (
            str(item.get("created_at") or ""),
            str(item.get("run_id") or ""),
        ))
        payload = {
            "index_schema_version": EXPERIMENT_SCHEMA_VERSION,
            "experiment_count": len(records),
            "experiments": records,
        }
        self._atomic_write_text(
            self.index_json_path,
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        )
        temporary_csv = self.index_csv_path.with_suffix(".csv.tmp")
        with temporary_csv.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=_INDEX_FIELDS)
            writer.writeheader()
            for record in records:
                row = {}
                for field in _INDEX_FIELDS:
                    value = record.get(field)
                    row[field] = (
                        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                        if isinstance(value, (dict, list, tuple)) else value
                    )
                writer.writerow(row)
        temporary_csv.replace(self.index_csv_path)
        return self.index_json_path, self.index_csv_path

    def _upsert_index(self, metadata: dict[str, Any]) -> None:
        payload = self._read_index_payload()
        if payload.get("index_schema_version") != EXPERIMENT_SCHEMA_VERSION:
            self.rebuild_index()
            payload = self._read_index_payload()
        run_id = metadata.get("run_id")
        records = [
            item for item in payload.get("experiments", [])
            if item.get("run_id") != run_id
        ]
        records.append(self._index_record(metadata))
        self._write_index(records)

    def replace_index_records(self, records: list[dict[str, Any]]) -> tuple[Path, Path]:
        """Replace the cached index from a trusted, already-validated record list.

        Maintenance tools use this after deleting selected run folders so the
        JSON and CSV indexes can be updated without recursively scanning every
        remaining experiment directory.
        """
        normalized = [self._index_record(record) for record in records]
        return self._write_index(normalized)

    def rebuild_index(self) -> tuple[Path, Path]:
        """Rebuild indexes from result folders after manual file operations."""
        self.root_directory.mkdir(parents=True, exist_ok=True)
        records: list[dict[str, Any]] = []
        for path in self.root_directory.rglob("experiment_metadata.json"):
            try:
                metadata = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            metadata.setdefault("relative_path", path.parent.relative_to(self.root_directory).as_posix())
            records.append(self._index_record(metadata))
        return self._write_index(records)

    def find_experiments(
        self,
        experiment_name: str | None = None,
        **filters: Any,
    ) -> list[dict[str, Any]]:
        """Search the cached index. Call ``rebuild_index`` after manual edits."""
        payload = self._read_index_payload()
        if (
            not self.index_json_path.is_file()
            or payload.get("index_schema_version") != EXPERIMENT_SCHEMA_VERSION
        ):
            self.rebuild_index()
            payload = self._read_index_payload()
        records = payload.get("experiments", [])
        if experiment_name is not None:
            expected = _safe_component(experiment_name, "unnamed_experiment")
            records = [item for item in records if item.get("experiment_name") == expected]
        minimum_steps = filters.pop("min_steps", None)
        maximum_steps = filters.pop("max_steps", None)
        matches = []
        for record in records:
            if any(record.get(key) != value for key, value in filters.items()):
                continue
            steps = record.get("steps")
            if minimum_steps is not None and (steps is None or steps < minimum_steps):
                continue
            if maximum_steps is not None and (steps is None or steps > maximum_steps):
                continue
            matches.append(record)
        return matches

    def find_runs(self, **filters: Any) -> list[dict[str, Any]]:
        """Compatibility alias for result-index searches."""
        return self.find_experiments(**filters)

    def _find_run_record(self, run_id: str) -> dict[str, Any]:
        matches = [item for item in self.find_experiments() if item.get("run_id") == run_id]
        if not matches:
            raise FileNotFoundError(f"Experiment run not found: {run_id}")
        if len(matches) > 1:
            raise ValueError(f"Duplicate run_id in experiment index: {run_id}")
        return matches[0]

    def load_run(self, run_id: str, *, load_steps: bool = False) -> dict[str, Any]:
        """Load one run; large JSONL histories are opt-in to avoid excess memory."""
        record = self._find_run_record(run_id)
        directory = self.root_directory / record["relative_path"]
        metadata = json.loads((directory / "experiment_metadata.json").read_text(encoding="utf-8"))
        summary_path = directory / "summary.json"
        summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
        result = {
            "run_id": run_id,
            "run_directory": directory,
            "experiment_directory": directory,
            "metadata": metadata,
            "summary": summary,
        }
        if load_steps:
            from simulation.records import StepRecord
            with (directory / "steps.jsonl").open("r", encoding="utf-8") as handle:
                result["steps"] = [
                    StepRecord.from_dict(json.loads(line))
                    for line in handle if line.strip()
                ]
        return result

    def iter_step_dicts(self, run_id: str) -> Iterator[dict[str, Any]]:
        """Stream raw step dictionaries from a run without loading all frames."""
        record = self._find_run_record(run_id)
        path = self.root_directory / record["relative_path"] / "steps.jsonl"
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield json.loads(line)

    def load_experiment(
        self,
        experiment_name: str,
        condition_fingerprint: str | None = None,
        *,
        run_id: str | None = None,
        load_steps: bool = False,
    ) -> dict[str, Any]:
        """Load a result by run ID, or by experiment name when unambiguous."""
        if run_id is not None:
            return self.load_run(run_id, load_steps=load_steps)
        matches = self.find_experiments(experiment_name)
        if condition_fingerprint is not None:
            matches = [item for item in matches if item.get("condition_fingerprint") == condition_fingerprint]
        if not matches:
            raise FileNotFoundError(f"No saved result for experiment: {experiment_name}")
        if len(matches) > 1:
            choices = ", ".join(str(item.get("run_id")) for item in matches[-8:])
            raise ValueError(
                "Multiple runs match this experiment. Specify run_id explicitly. "
                f"Recent run IDs: {choices}"
            )
        return self.load_run(str(matches[0]["run_id"]), load_steps=load_steps)


# Public compatibility name used by earlier project code.
ExperimentResultManager = SimulationRunManager
