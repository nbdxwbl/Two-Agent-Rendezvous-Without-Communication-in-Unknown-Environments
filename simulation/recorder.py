"""Persist every simulation transition and its final summary."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable

from maps.grid_map import GridMap
from maps.map_loader import save_movingai_map
from simulation.records import SimulationSummary, StepRecord


class SimulationRecorder:
    """Write raw JSONL transitions plus analysis-friendly CSV and summary files."""

    def __init__(self, run_manager: Any):
        self.run_manager = run_manager
        self.run_directory: Path | None = None
        self._started = False
        self._finalized = False

    def start(self, grid_map: GridMap, metadata: dict[str, Any]) -> Path:
        if self._started:
            raise RuntimeError("Recorder has already been started.")
        self.run_directory = self.run_manager.create_run(metadata)
        save_movingai_map(grid_map, self.run_directory / "map_snapshot.map")
        self.run_manager.update_metadata(
            self.run_directory,
            {"map_snapshot": "map_snapshot.map", "step_log": "steps.jsonl"},
        )
        self._started = True
        return self.run_directory

    def record_step(self, record: StepRecord) -> None:
        if not self._started or self.run_directory is None:
            raise RuntimeError("Recorder must be started before recording steps.")
        if self._finalized:
            raise RuntimeError("Cannot append to a finalized run.")
        path = self.run_directory / "steps.jsonl"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")

    def finalize(
        self,
        summary: SimulationSummary,
        records: Iterable[StepRecord],
    ) -> Path:
        if not self._started or self.run_directory is None:
            raise RuntimeError("Recorder must be started before finalization.")
        if self._finalized:
            return self.run_directory

        summary_data = summary.to_dict()
        (self.run_directory / "summary.json").write_text(
            json.dumps(summary_data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        trajectory_path = self.run_directory / "trajectory.csv"
        fields = [
            "step",
            "agent_a_x", "agent_a_y",
            "agent_b_x", "agent_b_y",
            "action_a", "action_b",
            "outcome_a", "outcome_b",
            "block_reason_a", "block_reason_b",
            "manhattan_distance", "status", "event",
        ]
        with trajectory_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for record in records:
                writer.writerow({
                    "step": record.step,
                    "agent_a_x": record.position_a_after[0],
                    "agent_a_y": record.position_a_after[1],
                    "agent_b_x": record.position_b_after[0],
                    "agent_b_y": record.position_b_after[1],
                    "action_a": record.action_a.value if record.action_a else "",
                    "action_b": record.action_b.value if record.action_b else "",
                    "outcome_a": record.result_a.outcome.value if record.result_a else "",
                    "outcome_b": record.result_b.outcome.value if record.result_b else "",
                    "block_reason_a": record.result_a.block_reason if record.result_a else "",
                    "block_reason_b": record.result_b.block_reason if record.result_b else "",
                    "manhattan_distance": record.manhattan_distance,
                    "status": record.status.value,
                    "event": record.event or "",
                })

        self.run_manager.finalize_run(self.run_directory, summary_data)
        self._finalized = True
        return self.run_directory
