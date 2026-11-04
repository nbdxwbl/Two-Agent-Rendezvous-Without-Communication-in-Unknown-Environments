"""Create, store, index, search, load, and validate reusable scenarios.

Scenario files are organized as:
    <scenario_directory>/<map_source>/<map_id>/<descriptive_filename>.json

Two machine-readable indexes are maintained at the scenario root:
    scenario_index.json
    scenario_index.csv

A scenario freezes the map identity, normalized map fingerprint, two start
positions, random seeds, and initial-condition constraints. Different
algorithms should reuse the same saved scenario for fair comparisons.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import csv
import json
from pathlib import Path
import re
from typing import Any, Sequence

from maps.base_map import Connectivity, Position
from maps.grid_map import GridMap
from simulation.position_validator import (
    sample_start_positions,
    validate_start_positions,
)


SCENARIO_SCHEMA_VERSION = 1
_SCENARIO_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_INDEX_JSON_NAME = "scenario_index.json"
_INDEX_CSV_NAME = "scenario_index.csv"

_INDEX_FIELDS = [
    "scenario_id",
    "map_source",
    "map_id",
    "map_width",
    "map_height",
    "agent_a_start",
    "agent_b_start",
    "start_seed",
    "map_seed",
    "connectivity",
    "require_distinct_starts",
    "require_same_component",
    "sampling_policy",
    "map_fingerprint",
    "relative_path",
]


def calculate_map_fingerprint(grid_map: GridMap) -> str:
    """Return a SHA-256 fingerprint of the normalized binary map."""
    header = f"{grid_map.width}x{grid_map.height}:".encode("ascii")
    return sha256(header + grid_map.grid.tobytes(order="C")).hexdigest()


def _normalize_position(value: Sequence[int], field_name: str) -> Position:
    if isinstance(value, (str, bytes)) or len(value) != 2:
        raise ValueError(f"{field_name} must be a two-value (x, y) coordinate.")
    x, y = value
    if (
        isinstance(x, bool)
        or isinstance(y, bool)
        or not isinstance(x, int)
        or not isinstance(y, int)
    ):
        raise ValueError(f"{field_name} coordinates must be integers.")
    return int(x), int(y)


def _safe_component(value: str, *, fallback: str = "unknown", max_length: int = 72) -> str:
    """Make a readable, filesystem-safe directory/file-name component."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value).strip())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-.")
    return (cleaned or fallback)[:max_length]


def _format_seed(seed: int | None) -> str:
    return f"seed{seed}" if seed is not None else "noseed"


@dataclass(frozen=True)
class ExperimentScenario:
    """Immutable and JSON-serializable initial conditions for one experiment."""

    scenario_id: str
    map_id: str
    map_source: str
    map_path: str | None
    map_fingerprint: str
    map_width: int
    map_height: int
    free_cell_count: int
    blocked_cell_count: int
    agent_a_start: Position
    agent_b_start: Position
    start_seed: int | None
    map_seed: int | None
    connectivity: int
    require_distinct_starts: bool
    require_same_component: bool
    sampling_policy: str
    schema_version: int = SCENARIO_SCHEMA_VERSION
    notes: str = ""

    def __post_init__(self) -> None:
        if not _SCENARIO_ID_PATTERN.fullmatch(self.scenario_id):
            raise ValueError(
                "scenario_id may contain only letters, numbers, '_' and '-', "
                "and must begin with a letter or number."
            )
        if not self.map_id:
            raise ValueError("map_id cannot be empty.")
        if self.connectivity not in (4, 8):
            raise ValueError("connectivity must be 4 or 8.")
        if self.map_width <= 0 or self.map_height <= 0:
            raise ValueError("Map dimensions must be positive.")
        if self.schema_version != SCENARIO_SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported scenario schema version: {self.schema_version}"
            )
        object.__setattr__(
            self, "agent_a_start",
            _normalize_position(self.agent_a_start, "agent_a_start"),
        )
        object.__setattr__(
            self, "agent_b_start",
            _normalize_position(self.agent_b_start, "agent_b_start"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert the scenario to a JSON-compatible dictionary."""
        data = asdict(self)
        data["agent_a_start"] = list(self.agent_a_start)
        data["agent_b_start"] = list(self.agent_b_start)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExperimentScenario":
        """Build a scenario from a dictionary loaded from JSON."""
        required = {
            "scenario_id", "map_id", "map_source", "map_fingerprint",
            "map_width", "map_height", "free_cell_count", "blocked_cell_count",
            "agent_a_start", "agent_b_start", "start_seed", "map_seed",
            "connectivity", "require_distinct_starts",
            "require_same_component", "sampling_policy",
        }
        missing = sorted(required - set(data))
        if missing:
            raise ValueError(f"Scenario file is missing fields: {missing}")

        payload = dict(data)
        payload["agent_a_start"] = tuple(payload["agent_a_start"])
        payload["agent_b_start"] = tuple(payload["agent_b_start"])
        return cls(**payload)


class ScenarioManager:
    """Manage reusable experiment scenarios and searchable indexes."""

    def __init__(self, scenario_directory: str | Path):
        self.scenario_directory = Path(scenario_directory)

    @property
    def index_json_path(self) -> Path:
        return self.scenario_directory / _INDEX_JSON_NAME

    @property
    def index_csv_path(self) -> Path:
        return self.scenario_directory / _INDEX_CSV_NAME

    def _organized_directory(self, scenario: ExperimentScenario) -> Path:
        source = _safe_component(scenario.map_source)
        map_id = _safe_component(scenario.map_id)
        return self.scenario_directory / source / map_id

    def _organized_path(self, scenario: ExperimentScenario) -> Path:
        source = _safe_component(scenario.map_source)
        map_id = _safe_component(scenario.map_id)
        connectivity = f"{scenario.connectivity}conn"
        distinct = "distinct" if scenario.require_distinct_starts else "allow-same"
        component = "samecomp" if scenario.require_same_component else "anycomp"
        seed = _format_seed(scenario.start_seed)
        scenario_id = _safe_component(scenario.scenario_id, max_length=48)
        filename = (
            f"{source}_{map_id}_{connectivity}_{distinct}_"
            f"{component}_{seed}_{scenario_id}.json"
        )
        return self._organized_directory(scenario) / filename

    def _scenario_files(self) -> list[Path]:
        """Find valid scenario JSON files, excluding the two index files."""
        if not self.scenario_directory.exists():
            return []
        files: list[Path] = []
        for path in self.scenario_directory.rglob("*.json"):
            if path.name in {_INDEX_JSON_NAME}:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                ExperimentScenario.from_dict(data)
            except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError):
                continue
            files.append(path)
        return sorted(files)

    def _record_from_file(self, path: Path) -> dict[str, Any]:
        data = json.loads(path.read_text(encoding="utf-8"))
        scenario = ExperimentScenario.from_dict(data)
        record = {
            "scenario_id": scenario.scenario_id,
            "map_source": scenario.map_source,
            "map_id": scenario.map_id,
            "map_width": scenario.map_width,
            "map_height": scenario.map_height,
            "agent_a_start": list(scenario.agent_a_start),
            "agent_b_start": list(scenario.agent_b_start),
            "start_seed": scenario.start_seed,
            "map_seed": scenario.map_seed,
            "connectivity": scenario.connectivity,
            "require_distinct_starts": scenario.require_distinct_starts,
            "require_same_component": scenario.require_same_component,
            "sampling_policy": scenario.sampling_policy,
            "map_fingerprint": scenario.map_fingerprint,
            "relative_path": path.relative_to(self.scenario_directory).as_posix(),
        }
        return record

    def rebuild_index(self) -> tuple[Path, Path]:
        """Rebuild JSON and CSV indexes from scenario files on disk.

        Rebuilding from the actual files makes the index recoverable if a
        scenario was copied, renamed, or deleted outside this manager.
        """
        self.scenario_directory.mkdir(parents=True, exist_ok=True)
        records = [self._record_from_file(p) for p in self._scenario_files()]
        records.sort(
            key=lambda item: (
                item["map_source"].lower(),
                item["map_id"].lower(),
                item["start_seed"] if item["start_seed"] is not None else -1,
                item["scenario_id"].lower(),
            )
        )

        index_payload = {
            "index_schema_version": 1,
            "scenario_count": len(records),
            "scenarios": records,
        }
        self._atomic_write_text(
            self.index_json_path,
            json.dumps(index_payload, ensure_ascii=False, indent=2) + "\n",
        )

        temporary_csv = self.index_csv_path.with_suffix(".csv.tmp")
        with temporary_csv.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=_INDEX_FIELDS)
            writer.writeheader()
            for record in records:
                row = dict(record)
                row["agent_a_start"] = json.dumps(row["agent_a_start"])
                row["agent_b_start"] = json.dumps(row["agent_b_start"])
                writer.writerow(row)
        temporary_csv.replace(self.index_csv_path)
        return self.index_json_path, self.index_csv_path

    @staticmethod
    def _atomic_write_text(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)

    def _read_index_records(self, *, rebuild_if_missing: bool = True) -> list[dict[str, Any]]:
        if not self.index_json_path.is_file():
            if rebuild_if_missing:
                self.rebuild_index()
            else:
                return []
        try:
            payload = json.loads(self.index_json_path.read_text(encoding="utf-8"))
            records = payload.get("scenarios", [])
            # Ignore stale index entries whose scenario file has disappeared.
            valid = [
                record for record in records
                if (self.scenario_directory / record.get("relative_path", "")).is_file()
            ]
            return valid
        except (OSError, json.JSONDecodeError, AttributeError):
            self.rebuild_index()
            payload = json.loads(self.index_json_path.read_text(encoding="utf-8"))
            return payload.get("scenarios", [])

    def _find_path_by_id(self, scenario_id: str) -> Path:
        if not _SCENARIO_ID_PATTERN.fullmatch(scenario_id):
            raise ValueError(f"Invalid scenario_id: {scenario_id!r}")
        records = self._read_index_records()
        matches = [r for r in records if r["scenario_id"] == scenario_id]
        if len(matches) > 1:
            raise ValueError(
                f"Scenario ID {scenario_id!r} is duplicated. Rebuild the index "
                "and assign unique scenario IDs."
            )
        if matches:
            return self.scenario_directory / matches[0]["relative_path"]

        # Backward compatibility with the previous flat layout:
        legacy_path = self.scenario_directory / f"{scenario_id}.json"
        if legacy_path.is_file():
            return legacy_path
        raise FileNotFoundError(
            f"Scenario {scenario_id!r} was not found under {self.scenario_directory}."
        )

    def scenario_path(self, scenario_id: str) -> Path:
        """Return the stored file path for a scenario ID."""
        return self._find_path_by_id(scenario_id)


    def next_scenario_id(self, prefix: str = "SCN") -> str:
        """Return the next unused sequential ID, e.g. SCN_001, SCN_002."""
        if not _SCENARIO_ID_PATTERN.fullmatch(prefix):
            raise ValueError(f"Invalid scenario ID prefix: {prefix!r}")

        used_numbers: set[int] = set()
        pattern = re.compile(rf"^{re.escape(prefix)}_(\d+)$")

        # Include indexed files and legacy flat files.
        records = self._read_index_records()
        ids = [record["scenario_id"] for record in records]
        if self.scenario_directory.exists():
            for path in self.scenario_directory.glob("*.json"):
                if path.name == _INDEX_JSON_NAME:
                    continue
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    ids.append(ExperimentScenario.from_dict(data).scenario_id)
                except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError):
                    continue

        for scenario_id in ids:
            match = pattern.fullmatch(scenario_id)
            if match:
                used_numbers.add(int(match.group(1)))

        number = 1
        while number in used_numbers:
            number += 1
        return f"{prefix}_{number:03d}"

    def create_scenario(
        self,
        grid_map: GridMap,
        *,
        scenario_id: str,
        map_id: str,
        map_source: str,
        map_path: str | Path | None = None,
        start_seed: int | None = 2026,
        map_seed: int | None = None,
        require_distinct_starts: bool = True,
        require_same_component: bool = True,
        connectivity: Connectivity = 4,
        agent_a_start: Sequence[int] | None = None,
        agent_b_start: Sequence[int] | None = None,
        notes: str = "",
        map_fingerprint: str | None = None,
    ) -> ExperimentScenario:
        """Create a scenario from random or manually specified initial positions."""
        if (agent_a_start is None) != (agent_b_start is None):
            raise ValueError(
                "Provide both agent_a_start and agent_b_start, or neither."
            )
        if connectivity not in (4, 8):
            raise ValueError("connectivity must be 4 or 8.")

        sampled_starts = agent_a_start is None
        if sampled_starts:
            starts = sample_start_positions(
                grid_map,
                count=2,
                seed=start_seed,
                require_distinct=require_distinct_starts,
                require_same_component=require_same_component,
                connectivity=connectivity,
            )
            start_a, start_b = starts
            if require_same_component:
                sampling_policy = "uniform_component_then_uniform_cells"
            elif require_distinct_starts:
                sampling_policy = "uniform_free_cells_without_replacement"
            else:
                sampling_policy = "uniform_free_cells_with_replacement"
        else:
            start_a = _normalize_position(agent_a_start, "agent_a_start")
            start_b = _normalize_position(agent_b_start, "agent_b_start")
            sampling_policy = "manual_positions"
            validate_start_positions(
                grid_map,
                start_a,
                start_b,
                require_distinct=require_distinct_starts,
                require_same_component=require_same_component,
                connectivity=connectivity,
            )

        normalized_map_path: str | None = None
        if map_path is not None:
            path = Path(map_path)
            try:
                normalized_map_path = path.resolve().relative_to(
                    Path.cwd().resolve()
                ).as_posix()
            except ValueError:
                normalized_map_path = str(path.resolve())

        return ExperimentScenario(
            scenario_id=scenario_id,
            map_id=map_id,
            map_source=map_source,
            map_path=normalized_map_path,
            map_fingerprint=map_fingerprint or calculate_map_fingerprint(grid_map),
            map_width=grid_map.width,
            map_height=grid_map.height,
            free_cell_count=grid_map.free_cell_count,
            blocked_cell_count=grid_map.blocked_cell_count,
            agent_a_start=start_a,
            agent_b_start=start_b,
            start_seed=start_seed if sampling_policy != "manual_positions" else None,
            map_seed=map_seed,
            connectivity=int(connectivity),
            require_distinct_starts=require_distinct_starts,
            require_same_component=require_same_component,
            sampling_policy=sampling_policy,
            notes=notes,
        )

    def save_scenario(
        self,
        scenario: ExperimentScenario,
        *,
        overwrite: bool = False,
    ) -> Path:
        """Save in the organized folder and refresh both indexes."""
        existing_records = self._read_index_records()
        same_id = [r for r in existing_records if r["scenario_id"] == scenario.scenario_id]
        legacy_path = self.scenario_directory / f"{scenario.scenario_id}.json"

        if (same_id or legacy_path.exists()) and not overwrite:
            existing_path = (
                self.scenario_directory / same_id[0]["relative_path"]
                if same_id else legacy_path
            )
            raise FileExistsError(
                f"Scenario ID already exists: {scenario.scenario_id} ({existing_path}). "
                "Choose a new scenario_id or explicitly set overwrite=True."
            )

        target = self._organized_path(scenario)
        target.parent.mkdir(parents=True, exist_ok=True)

        if target.exists() and not overwrite:
            raise FileExistsError(f"Scenario file already exists: {target}")

        # Write target first, then remove the previous file when overwriting.
        self._atomic_write_text(
            target,
            json.dumps(scenario.to_dict(), ensure_ascii=False, indent=2) + "\n",
        )

        if overwrite:
            for record in same_id:
                old_path = self.scenario_directory / record["relative_path"]
                if old_path != target and old_path.is_file():
                    old_path.unlink()
            if legacy_path.is_file() and legacy_path != target:
                legacy_path.unlink()

        self.rebuild_index()
        return target

    def load_scenario(
        self,
        scenario_id: str,
        grid_map: GridMap,
        *,
        verify_map_fingerprint: bool = True,
    ) -> ExperimentScenario:
        """Load a saved scenario and validate it against the supplied map."""
        path = self._find_path_by_id(scenario_id)
        data = json.loads(path.read_text(encoding="utf-8"))
        scenario = ExperimentScenario.from_dict(data)
        if scenario.scenario_id != scenario_id:
            raise ValueError(
                f"Scenario ID mismatch: requested {scenario_id}, "
                f"file contains {scenario.scenario_id}."
            )
        self.validate_scenario(
            scenario,
            grid_map,
            verify_map_fingerprint=verify_map_fingerprint,
        )
        return scenario

    def find_scenarios(
        self,
        *,
        map_id: str | None = None,
        map_source: str | None = None,
        connectivity: int | None = None,
        require_distinct_starts: bool | None = None,
        require_same_component: bool | None = None,
        start_seed: int | None = None,
        start_seed_range: tuple[int, int] | None = None,
        agent_a_start: Sequence[int] | None = None,
        agent_b_start: Sequence[int] | None = None,
    ) -> list[ExperimentScenario]:
        """Search scenarios by map, constraints, seed, or exact start coordinate.

        All supplied filters are combined with AND semantics.
        """
        if start_seed is not None and start_seed_range is not None:
            raise ValueError("Use start_seed or start_seed_range, not both.")
        if start_seed_range is not None:
            lower, upper = start_seed_range
            if lower > upper:
                raise ValueError("start_seed_range lower bound exceeds upper bound.")

        records = self._read_index_records()
        matches: list[ExperimentScenario] = []

        for record in records:
            if map_id is not None and record["map_id"] != map_id:
                continue
            if map_source is not None and record["map_source"] != map_source:
                continue
            if connectivity is not None and record["connectivity"] != connectivity:
                continue
            if (
                require_distinct_starts is not None
                and record["require_distinct_starts"] != require_distinct_starts
            ):
                continue
            if (
                require_same_component is not None
                and record["require_same_component"] != require_same_component
            ):
                continue
            seed = record["start_seed"]
            if start_seed is not None and seed != start_seed:
                continue
            if start_seed_range is not None:
                if seed is None or not start_seed_range[0] <= seed <= start_seed_range[1]:
                    continue
            if agent_a_start is not None and record["agent_a_start"] != list(agent_a_start):
                continue
            if agent_b_start is not None and record["agent_b_start"] != list(agent_b_start):
                continue

            path = self.scenario_directory / record["relative_path"]
            data = json.loads(path.read_text(encoding="utf-8"))
            matches.append(ExperimentScenario.from_dict(data))

        return matches

    def find_scenario_records(self, **filters: Any) -> list[dict[str, Any]]:
        """Return matching index records, including each JSON relative path."""
        found = self.find_scenarios(**filters)
        records_by_id = {
            record["scenario_id"]: record
            for record in self._read_index_records()
        }
        return [records_by_id[item.scenario_id] for item in found]

    def delete_scenario(self, scenario_id: str) -> Path:
        """Delete one scenario and refresh both indexes."""
        path = self._find_path_by_id(scenario_id)
        path.unlink()
        self.rebuild_index()
        return path

    def migrate_legacy_scenarios(self) -> list[Path]:
        """Move old flat <scenario_id>.json files into the organized layout.

        This is safe to run repeatedly. Files already in subfolders are left
        untouched. If a target already exists, the legacy file is retained and
        a FileExistsError is raised rather than silently overwriting data.
        """
        self.scenario_directory.mkdir(parents=True, exist_ok=True)
        migrated: list[Path] = []

        for legacy_path in sorted(self.scenario_directory.glob("*.json")):
            if legacy_path.name == _INDEX_JSON_NAME:
                continue
            try:
                data = json.loads(legacy_path.read_text(encoding="utf-8"))
                scenario = ExperimentScenario.from_dict(data)
            except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError):
                continue

            target = self._organized_path(scenario)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise FileExistsError(
                    f"Cannot migrate {legacy_path}: target already exists: {target}"
                )
            legacy_path.replace(target)
            migrated.append(target)

        self.rebuild_index()
        return migrated

    @staticmethod
    def validate_scenario(
        scenario: ExperimentScenario,
        grid_map: GridMap,
        *,
        verify_map_fingerprint: bool = True,
    ) -> bool:
        """Check map dimensions/fingerprint and both stored initial positions."""
        if grid_map.width != scenario.map_width or grid_map.height != scenario.map_height:
            raise ValueError(
                "Scenario map dimensions do not match the supplied map: "
                f"scenario={scenario.map_width}x{scenario.map_height}, "
                f"current={grid_map.width}x{grid_map.height}."
            )

        if verify_map_fingerprint:
            current_fingerprint = calculate_map_fingerprint(grid_map)
            if current_fingerprint != scenario.map_fingerprint:
                raise ValueError(
                    "Map fingerprint mismatch. The supplied map content differs "
                    "from the map used to create this scenario."
                )

        validate_start_positions(
            grid_map,
            scenario.agent_a_start,
            scenario.agent_b_start,
            require_distinct=scenario.require_distinct_starts,
            require_same_component=scenario.require_same_component,
            connectivity=scenario.connectivity,  # type: ignore[arg-type]
        )
        return True
