"""Name-based experiment result storage with condition-based replacement.

New layout:
    <root>/<experiment_name>/<condition_fingerprint>/

There are no sequential RUN IDs. Re-running the same experiment name with
identical scientific conditions replaces that result folder. Different
conditions under the same name are retained as separate fingerprint folders.
Legacy RUN-based folders remain readable through ``load_run`` when possible.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
from typing import Any


EXPERIMENT_SCHEMA_VERSION = 2
_INDEX_JSON_NAME = "experiment_index.json"
_INDEX_CSV_NAME = "experiment_index.csv"
_INDEX_FIELDS = [
    "experiment_name",
    "condition_fingerprint",
    "map_source",
    "map_id",
    "scenario_id",
    "algorithm_a",
    "algorithm_b",
    "algorithm_seed",
    "status",
    "success",
    "steps",
    "max_steps",
    "initial_distance",
    "final_distance",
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
    "created_at",
    "finished_at",
    "relative_path",
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_component(value: Any, fallback: str = "unknown", max_length: int = 72) -> str:
    cleaned = re.sub(r"[^\w.-]+", "-", str(value or "").strip(), flags=re.UNICODE)
    cleaned = re.sub(r"-+", "-", cleaned).strip("-.")
    return (cleaned or fallback)[:max_length]


def _canonical_json(payload: Any) -> str:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    )


def calculate_condition_fingerprint(conditions: dict[str, Any]) -> str:
    """Return a stable SHA-256 key for the scientific conditions of a run."""
    return hashlib.sha256(_canonical_json(conditions).encode("utf-8")).hexdigest()


class SimulationRunManager:
    """Manage experiment outputs by human-readable name and condition hash."""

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

    def _metadata_paths(self) -> list[Path]:
        if not self.root_directory.exists():
            return []
        return sorted(self.root_directory.rglob("experiment_metadata.json"))

    def _legacy_metadata_paths(self) -> list[Path]:
        if not self.root_directory.exists():
            return []
        return sorted(self.root_directory.rglob("run_metadata.json"))

    @staticmethod
    def _write_json(path: Path, payload: dict[str, Any]) -> None:
        content = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        SimulationRunManager._atomic_write_text(path, content)

    @staticmethod
    def _default_conditions(metadata: dict[str, Any]) -> dict[str, Any]:
        """Build a conservative condition set for callers without explicit data."""
        keys = (
            "model_version", "map_source", "map_id", "map_fingerprint",
            "map_width", "map_height", "scenario", "scenario_id",
            "agent_a_start", "agent_b_start", "algorithm_a", "algorithm_b",
            "algorithm_seed", "agent_a_algorithm_seed", "agent_b_algorithm_seed",
            "algorithm_a_config", "algorithm_b_config", "max_steps",
            "model_assumptions",
        )
        return {key: metadata.get(key) for key in keys if key in metadata}

    def create_run(self, metadata: dict[str, Any]) -> Path:
        """Create an experiment result folder, replacing an identical prior run."""
        self.root_directory.mkdir(parents=True, exist_ok=True)
        payload = dict(metadata)
        experiment_name = _safe_component(
            payload.get("experiment_name") or payload.get("map_id") or "unnamed_experiment",
            "unnamed_experiment",
        )
        conditions = payload.get("experiment_conditions")
        if not isinstance(conditions, dict) or not conditions:
            conditions = self._default_conditions(payload)
        fingerprint = calculate_condition_fingerprint(conditions)
        experiment_directory = self.root_directory / experiment_name
        result_directory = experiment_directory / fingerprint[:16]

        # Exact same name + conditions means the old output is redundant.
        # Remove the complete old result (including GIF and partial logs) before
        # creating a clean replacement.
        if result_directory.exists():
            shutil.rmtree(result_directory)
        result_directory.mkdir(parents=True, exist_ok=False)

        payload.update({
            "experiment_schema_version": EXPERIMENT_SCHEMA_VERSION,
            "experiment_name": experiment_name,
            "condition_fingerprint": fingerprint,
            "experiment_conditions": conditions,
            "status": "running",
            "success": None,
            "steps": 0,
            "created_at": _utc_now(),
            "finished_at": None,
            "relative_path": result_directory.relative_to(self.root_directory).as_posix(),
        })
        self._write_json(result_directory / "experiment_metadata.json", payload)
        (result_directory / "steps.jsonl").touch()
        self.rebuild_index()
        return result_directory

    def update_metadata(self, result_directory: str | Path, updates: dict[str, Any]) -> Path:
        path = Path(result_directory) / "experiment_metadata.json"
        if not path.exists():
            # Compatibility for a result folder created by the previous version.
            path = Path(result_directory) / "run_metadata.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(updates)
        self._write_json(path, data)
        self.rebuild_index()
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
        self.rebuild_index()

    def rebuild_index(self) -> tuple[Path, Path]:
        self.root_directory.mkdir(parents=True, exist_ok=True)
        records: list[dict[str, Any]] = []
        for path in self._metadata_paths():
            try:
                metadata = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            record = {field: metadata.get(field) for field in _INDEX_FIELDS}
            record["relative_path"] = path.parent.relative_to(self.root_directory).as_posix()
            records.append(record)

        # Include legacy runs in the index without creating or assigning new IDs.
        for path in self._legacy_metadata_paths():
            try:
                metadata = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            record = {field: metadata.get(field) for field in _INDEX_FIELDS}
            record["experiment_name"] = record.get("experiment_name") or metadata.get("map_id") or "legacy"
            record["condition_fingerprint"] = record.get("condition_fingerprint") or "legacy"
            record["relative_path"] = path.parent.relative_to(self.root_directory).as_posix()
            records.append(record)

        records.sort(key=lambda item: (
            str(item.get("experiment_name", "")).lower(),
            str(item.get("condition_fingerprint", "")),
        ))
        payload = {
            "index_schema_version": 2,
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
            writer.writerows(records)
        temporary_csv.replace(self.index_csv_path)
        return self.index_json_path, self.index_csv_path

    def find_experiments(self, experiment_name: str | None = None, **filters: Any) -> list[dict[str, Any]]:
        """List saved results, optionally restricted to an experiment name."""
        self.rebuild_index()
        payload = json.loads(self.index_json_path.read_text(encoding="utf-8"))
        records = payload["experiments"]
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

    # Compatibility alias: the API now returns named experiments, not RUN IDs.
    def find_runs(self, **filters: Any) -> list[dict[str, Any]]:
        return self.find_experiments(**filters)

    def _find_result_directory(
        self, experiment_name: str, condition_fingerprint: str | None = None
    ) -> Path:
        matches = self.find_experiments(experiment_name)
        if condition_fingerprint is not None:
            matches = [
                item for item in matches
                if item.get("condition_fingerprint") == condition_fingerprint
                or str(item.get("condition_fingerprint", "")).startswith(condition_fingerprint)
            ]
        if not matches:
            raise FileNotFoundError(f"No saved result for experiment: {experiment_name}")
        if len(matches) > 1:
            choices = ", ".join(str(item["condition_fingerprint"])[:16] for item in matches)
            raise ValueError(
                f"Experiment name {experiment_name!r} has multiple condition sets. "
                f"Specify condition_fingerprint. Available: {choices}"
            )
        return self.root_directory / matches[0]["relative_path"]

    def load_experiment(
        self, experiment_name: str, condition_fingerprint: str | None = None
    ) -> dict[str, Any]:
        """Load a named experiment; a fingerprint is required if its name has variants."""
        result_directory = self._find_result_directory(experiment_name, condition_fingerprint)
        metadata_path = result_directory / "experiment_metadata.json"
        if not metadata_path.exists():
            metadata_path = result_directory / "run_metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        steps_path = result_directory / "steps.jsonl"
        step_data = [
            json.loads(line)
            for line in steps_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ] if steps_path.exists() else []
        from simulation.records import StepRecord
        steps = [StepRecord.from_dict(item) for item in step_data]
        summary_path = result_directory / "summary.json"
        summary = (
            json.loads(summary_path.read_text(encoding="utf-8"))
            if summary_path.exists() else None
        )
        return {
            "run_directory": result_directory,
            "experiment_directory": result_directory,
            "metadata": metadata,
            "steps": steps,
            "summary": summary,
        }

    def load_run(self, run_id: str) -> dict[str, Any]:
        """Read a legacy RUN-ID result for backward compatibility only."""
        for path in self._legacy_metadata_paths():
            try:
                metadata = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if metadata.get("run_id") == run_id:
                directory = path.parent
                steps_path = directory / "steps.jsonl"
                step_data = [
                    json.loads(line) for line in steps_path.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ] if steps_path.exists() else []
                from simulation.records import StepRecord
                summary_path = directory / "summary.json"
                return {
                    "run_directory": directory,
                    "metadata": metadata,
                    "steps": [StepRecord.from_dict(item) for item in step_data],
                    "summary": json.loads(summary_path.read_text(encoding="utf-8"))
                    if summary_path.exists() else None,
                }
        raise FileNotFoundError(f"Legacy simulation run not found: {run_id}")


# Keep the public class name used by the simulation engine and older imports.
ExperimentResultManager = SimulationRunManager
