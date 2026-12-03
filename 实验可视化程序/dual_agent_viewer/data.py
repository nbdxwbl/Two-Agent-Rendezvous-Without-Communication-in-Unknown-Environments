from __future__ import annotations

import csv
from array import array
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class ExperimentData:
    run_dir: Path
    metadata: dict[str, Any]
    summary: dict[str, Any]
    grid: np.ndarray
    steps_path: Path
    map_path: Path

    @property
    def height(self) -> int:
        return int(self.grid.shape[0])

    @property
    def width(self) -> int:
        return int(self.grid.shape[1])

    @property
    def algorithm_a(self) -> str:
        return str(self.metadata.get("algorithm_a", "Unknown"))

    @property
    def algorithm_b(self) -> str:
        return str(self.metadata.get("algorithm_b", "Unknown"))


class ExperimentReader:
    """Read a saved experiment by line offsets; never preload all frame objects."""

    def __init__(self, run_dir: str | Path, steps_path: str | Path | None = None):
        self.run_dir = Path(run_dir).expanduser().resolve()
        if not self.run_dir.is_dir():
            raise FileNotFoundError(f"Experiment directory does not exist: {self.run_dir}")

        self.metadata = self._read_json(self.run_dir / "experiment_metadata.json", optional=True)
        self.summary = self._read_json(self.run_dir / "summary.json", optional=True)
        self.map_path = self._resolve_map_path()
        self.steps_path = Path(steps_path).expanduser().resolve() if steps_path else self.run_dir / "steps.jsonl"
        if not self.steps_path.exists():
            raise FileNotFoundError("steps.jsonl was not found in the selected experiment folder.")
        self.grid = self._load_movingai_map(self.map_path)
        self._offsets = array("Q")
        self._indexed_size = 0
        self._handle = self.steps_path.open("rb")
        self.refresh_index()
        if not self._offsets:
            self.close()
            raise ValueError("steps.jsonl contains no complete records.")

    @staticmethod
    def _read_json(path: Path, optional: bool = False) -> dict[str, Any]:
        if not path.exists():
            if optional:
                return {}
            raise FileNotFoundError(path)
        try:
            with path.open("r", encoding="utf-8-sig") as handle:
                value = json.load(handle)
            return value if isinstance(value, dict) else {}
        except Exception as exc:
            if optional:
                return {}
            raise ValueError(f"Cannot read {path.name}: {exc}") from exc

    def _resolve_map_path(self) -> Path:
        candidates: list[Path] = []
        configured = self.metadata.get("map_snapshot")
        if configured:
            candidates.append(self.run_dir / str(configured))
        candidates.extend([
            self.run_dir / "map_snapshot.map",
            self.run_dir / "map.map",
        ])
        for candidate in candidates:
            if candidate.is_file():
                return candidate.resolve()
        raise FileNotFoundError("Map file not found. Expected map_snapshot.map or map.map.")

    @staticmethod
    def _load_movingai_map(path: Path) -> np.ndarray:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        try:
            map_index = next(i for i, line in enumerate(lines) if line.strip().lower() == "map")
        except StopIteration as exc:
            raise ValueError("Unsupported map format: missing MovingAI 'map' header.") from exc
        header: dict[str, str] = {}
        for line in lines[:map_index]:
            parts = line.strip().split(maxsplit=1)
            if len(parts) == 2:
                header[parts[0].lower()] = parts[1]
        rows = lines[map_index + 1:]
        if "height" in header:
            rows = rows[:int(header["height"])]
        if not rows:
            raise ValueError("Map file contains no map rows.")
        width = int(header.get("width", len(rows[0])))
        if any(len(row) != width for row in rows):
            raise ValueError("Map rows have inconsistent widths.")
        if "height" in header and len(rows) != int(header["height"]):
            raise ValueError("Map row count does not match the height header.")
        # 0 = traversable, 1 = obstacle. Standard MovingAI blocked symbols are supported.
        blocked = set("@OTW#X")
        grid = np.zeros((len(rows), width), dtype=np.uint8)
        for y, row in enumerate(rows):
            for x, char in enumerate(row):
                if char in blocked:
                    grid[y, x] = 1
                elif char in ".GS_":
                    grid[y, x] = 0
                else:
                    raise ValueError(f"Unsupported map symbol {char!r} at ({x}, {y}).")
        return grid

    def refresh_index(self) -> int:
        """Append byte offsets for complete JSONL rows; partial tail rows are deferred."""
        size = self.steps_path.stat().st_size
        if size < self._indexed_size:
            self._offsets = array("Q")
            self._indexed_size = 0
            if self._handle is not None:
                self._handle.close()
            self._handle = self.steps_path.open("rb")
        if size == self._indexed_size:
            return 0
        old_count = len(self._offsets)
        with self.steps_path.open("rb") as handle:
            handle.seek(self._indexed_size)
            while True:
                offset = handle.tell()
                line = handle.readline()
                if not line:
                    self._indexed_size = handle.tell()
                    break
                if not line.strip():
                    self._indexed_size = handle.tell()
                    continue
                if not line.endswith(b"\n"):
                    try:
                        json.loads(line.decode("utf-8"))
                    except Exception:
                        # Keep the byte index at the start of this partial row.
                        break
                    self._offsets.append(offset)
                    self._indexed_size = handle.tell()
                    break
                self._offsets.append(offset)
                self._indexed_size = handle.tell()
        return len(self._offsets) - old_count

    @property
    def height(self) -> int:
        return int(self.grid.shape[0])

    @property
    def width(self) -> int:
        return int(self.grid.shape[1])

    @property
    def total_records(self) -> int:
        return len(self._offsets)

    def read_step(self, index: int) -> dict[str, Any]:
        if index < 0 or index >= len(self._offsets):
            raise IndexError(f"Step index {index} is outside 0..{len(self._offsets) - 1}.")
        if self._handle is None or self._handle.closed:
            self._handle = self.steps_path.open("rb")
        self._handle.seek(self._offsets[index])
        raw = self._handle.readline()
        try:
            value = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"Cannot parse JSONL record {index}: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"JSONL record {index} is not an object.")
        return value


    def close(self) -> None:
        if self._handle is not None and not self._handle.closed:
            self._handle.close()



def find_experiment_folders(root: str | Path) -> list[Path]:
    """Find folders containing both steps.jsonl and a supported map snapshot."""
    root_path = Path(root).expanduser().resolve()
    if not root_path.is_dir():
        raise NotADirectoryError(root_path)
    if (root_path / "steps.jsonl").is_file() and any(
        (root_path / name).is_file() for name in ("map_snapshot.map", "map.map")
    ):
        return [root_path]

    found: list[Path] = []
    excluded = {".git", "__pycache__", ".venv", "venv", "node_modules", "dist", "build"}
    for current, dirs, files in os.walk(root_path):
        dirs[:] = sorted(d for d in dirs if d not in excluded and not d.startswith("."))
        names = set(files)
        if "steps.jsonl" in names and ({"map_snapshot.map", "map.map"} & names):
            found.append(Path(current).resolve())
            dirs[:] = []
    return sorted(found, key=lambda p: str(p).lower())



def read_csv_trajectory(path: str | Path) -> list[dict[str, Any]]:
    """Small helper for diagnostics; the primary playback source is steps.jsonl."""
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))
