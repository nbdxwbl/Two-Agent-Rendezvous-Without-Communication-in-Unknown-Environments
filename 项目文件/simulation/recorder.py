"""Stream experiment records to disk with bounded memory and file overhead."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from maps.grid_map import GridMap
from maps.map_loader import save_movingai_map
from simulation.records import SimulationSummary, StepRecord


_TRAJECTORY_FIELDS = [
    "step",
    "agent_a_x", "agent_a_y",
    "agent_b_x", "agent_b_y",
    "action_a", "action_b",
    "outcome_a", "outcome_b",
    "block_reason_a", "block_reason_b",
    "manhattan_distance", "status", "event",
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SimulationRecorder:
    """Write JSONL and trajectory CSV incrementally during the simulation.

    The step log is opened once per run and flushed periodically. This avoids
    opening/closing the file for every simulation step and avoids rebuilding a
    second in-memory history merely to export CSV at the end.
    """

    def __init__(
        self,
        run_manager: Any,
        *,
        config_snapshot: dict[str, Any] | None = None,
        flush_every_steps: int = 256,
        save_trajectory_csv: bool = True,
    ) -> None:
        if isinstance(flush_every_steps, bool) or not isinstance(flush_every_steps, int) or flush_every_steps <= 0:
            raise ValueError("flush_every_steps must be a positive integer.")
        if not isinstance(save_trajectory_csv, bool):
            raise ValueError("save_trajectory_csv must be boolean")
        self.save_trajectory_csv = save_trajectory_csv
        self.run_manager = run_manager
        self.config_snapshot = config_snapshot
        self.flush_every_steps = flush_every_steps
        self.run_directory: Path | None = None
        self._steps_handle = None
        self._trajectory_handle = None
        self._trajectory_writer = None
        # Keep at most ``flush_every_steps`` serialized records in memory, then
        # issue one JSONL write and one CSV writerows call. The buffer is
        # flushed on finalize/abort as well, so no accepted step is lost.
        self._pending_step_lines: list[str] = []
        self._pending_trajectory_rows: list[dict[str, Any]] = []
        self._started = False
        self._finalized = False
        self._steps_written = 0

    @property
    def steps_written(self) -> int:
        return self._steps_written

    def start(self, grid_map: GridMap, metadata: dict[str, Any]) -> Path:
        if self._started:
            raise RuntimeError("Recorder has already been started.")

        self.run_directory = self.run_manager.create_run(metadata)
        save_movingai_map(grid_map, self.run_directory / "map_snapshot.map")
        if self.config_snapshot is not None:
            (self.run_directory / "config_snapshot.json").write_text(
                json.dumps(self.config_snapshot, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        self.run_manager.update_metadata(
            self.run_directory,
            {
                "map_snapshot": "map_snapshot.map",
                "step_log": "steps.jsonl",
                "trajectory": "trajectory.csv" if self.save_trajectory_csv else None,
                "config_snapshot": "config_snapshot.json" if self.config_snapshot is not None else None,
            },
        )

        self._steps_handle = (self.run_directory / "steps.jsonl").open(
            "w", encoding="utf-8", newline="\n"
        )
        if self.save_trajectory_csv:
            self._trajectory_handle = (self.run_directory / "trajectory.csv").open(
                "w", encoding="utf-8-sig", newline=""
            )
            self._trajectory_writer = csv.DictWriter(
                self._trajectory_handle, fieldnames=_TRAJECTORY_FIELDS
            )
            self._trajectory_writer.writeheader()
        self._started = True
        return self.run_directory

    @staticmethod
    def _trajectory_row(record: StepRecord) -> dict[str, Any]:
        return {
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
        }

    def record_step(self, record: StepRecord) -> None:
        if not self._started or self.run_directory is None:
            raise RuntimeError("Recorder must be started before recording steps.")
        if self._finalized:
            raise RuntimeError("Cannot append to a finalized run.")
        assert self._steps_handle is not None

        payload = json.dumps(
            record.to_dict(), ensure_ascii=False, separators=(",", ":")
        )
        trajectory_row = (
            self._trajectory_row(record) if self._trajectory_writer is not None else None
        )
        self._pending_step_lines.append(payload + "\n")
        if trajectory_row is not None:
            self._pending_trajectory_rows.append(trajectory_row)
        self._steps_written += 1

        if self._steps_written % self.flush_every_steps == 0:
            self._flush_handles()

    def _flush_handles(self) -> None:
        if self._steps_handle is not None and not self._steps_handle.closed:
            if self._pending_step_lines:
                self._steps_handle.writelines(self._pending_step_lines)
                self._pending_step_lines.clear()
            self._steps_handle.flush()
        if self._trajectory_handle is not None and not self._trajectory_handle.closed:
            if self._trajectory_writer is not None and self._pending_trajectory_rows:
                self._trajectory_writer.writerows(self._pending_trajectory_rows)
                self._pending_trajectory_rows.clear()
            self._trajectory_handle.flush()

    def _close_handles(self) -> None:
        self._flush_handles()
        if self._steps_handle is not None and not self._steps_handle.closed:
            self._steps_handle.close()
        if self._trajectory_handle is not None and not self._trajectory_handle.closed:
            self._trajectory_handle.close()

    def finalize(
        self,
        summary: SimulationSummary,
        records=None,
        metadata_updates: dict[str, Any] | None = None,
    ) -> Path:
        """Finalize metadata; ``records`` remains accepted for API compatibility."""
        if not self._started or self.run_directory is None:
            raise RuntimeError("Recorder must be started before finalization.")
        if self._finalized:
            return self.run_directory

        # Backward-compatible fallback for callers that used the former
        # finalize(summary, records) API without calling record_step().
        if self._steps_written == 0 and records is not None:
            for record in records:
                self.record_step(record)

        summary_data = summary.to_dict()
        (self.run_directory / "summary.json").write_text(
            json.dumps(summary_data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        try:
            self._close_handles()
            if metadata_updates:
                self.run_manager.update_metadata(self.run_directory, metadata_updates)
            self.run_manager.finalize_run(
                self.run_directory,
                {**summary_data, "steps_written": self._steps_written},
            )
        finally:
            self._close_handles()
        self._finalized = True
        return self.run_directory

    def abort(self, error: BaseException | None = None) -> None:
        """Close partial files and index an interrupted run without hiding errors."""
        if self.run_directory is None or self._finalized:
            self._close_handles()
            return
        self._close_handles()
        self.run_manager.mark_interrupted(
            self.run_directory,
            steps_written=self._steps_written,
            error=(f"{type(error).__name__}: {error}" if error is not None else None),
        )
        self._finalized = True
