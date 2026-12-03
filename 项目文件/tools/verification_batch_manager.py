"""Run map-registry verification batches without writing per-run artifacts.

The runner executes each case in memory (no recorder, run directory, scenario
file, step log, trajectory CSV, map snapshot, or config snapshot). It writes
only one final per-case CSV and one aggregate JSON report to ``results/verification/``.

From the project root:
    python -m tools.verification_batch_manager \
        --config configs/batches/all_maps_verification.json
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
from typing import Any

from algorithms.names import (
    algorithm_result_label,
    canonical_algorithm_name,
    handedness_from_alias,
)
from experiments.experiment_config import ExperimentConfig
from experiments.scenario_manager import ScenarioManager, calculate_map_fingerprint
from maps.map_registry import MapRegistry
from simulation.agent import VerificationAgent
from simulation.records import Action, CellState, LocalObservation, SimulationStatus
from simulation.rendezvous import check_rendezvous
from simulation.simulator import Simulator

from tools.batch_experiment_manager import (
    canonical_json,
    expand_cases,
    fingerprint,
    load_json,
    resolve_project_path,
    utc_now,
    build_summary_filename,
    SUMMARY_FIELDS,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "batches" / "all_maps_verification.json"

# Keep the lightweight verification CSV byte-for-byte schema-compatible with
# the regular batch summary. The output directory distinguishes the workflow.
CSV_FIELDS = SUMMARY_FIELDS


def _load_registry_entries(config: dict[str, Any]) -> tuple[MapRegistry, list[dict[str, Any]]]:
    registry_cfg = config.get("map_registry", {})
    if not isinstance(registry_cfg, dict):
        raise ValueError("map_registry must be a JSON object")
    active_only = registry_cfg.get("active_only", True)
    if not isinstance(active_only, bool):
        raise ValueError("map_registry.active_only must be boolean")

    registry_path = resolve_project_path(
        registry_cfg.get("path", "maps/map_registry.json")
    )
    registry = MapRegistry(registry_path)
    entries = registry.list_maps(active_only=active_only)

    categories = registry_cfg.get("categories")
    if categories is not None:
        if not isinstance(categories, list) or not categories:
            raise ValueError("map_registry.categories must be a non-empty list when supplied")
        if any(not isinstance(value, str) or not value.strip() for value in categories):
            raise ValueError("map_registry.categories must contain non-empty strings")
        unknown_categories = sorted(set(categories) - {item.get("category") for item in entries})
        if unknown_categories:
            raise ValueError(f"Unknown map categories in registry filter: {unknown_categories}")
        allowed_categories = set(categories)
        entries = [item for item in entries if item.get("category") in allowed_categories]

    map_ids = registry_cfg.get("map_ids")
    if map_ids is not None:
        if not isinstance(map_ids, list) or not map_ids:
            raise ValueError("map_registry.map_ids must be a non-empty list when supplied")
        if any(not isinstance(value, str) or not value.strip() for value in map_ids):
            raise ValueError("map_registry.map_ids must contain non-empty strings")
        requested = set(map_ids)
        available = {item["map_id"] for item in entries}
        missing = sorted(requested - available)
        if missing:
            raise ValueError(f"Map IDs are not available under the current registry filters: {missing}")
        entries = [item for item in entries if item["map_id"] in requested]

    entries.sort(key=lambda item: (str(item.get("category", "")), str(item.get("map_id", ""))))
    if not entries:
        raise ValueError("The map registry filter selected zero maps")
    return registry, entries


def prepare_cases(config_path: str | Path) -> tuple[dict[str, Any], MapRegistry, list[dict[str, Any]], list[dict[str, Any]]]:
    """Load verification config, selected registry maps, and expanded cases."""
    path = resolve_project_path(config_path)
    config = load_json(path)
    # The verification batch name is generated from the final expanded cases
    # when execution starts; no manually maintained name is required.
    output_dir = config.get("output_dir", "results/verification")
    if not isinstance(output_dir, str) or not output_dir.strip():
        raise ValueError("output_dir must be a non-empty path string")

    base_path = resolve_project_path(
        config.get("base_config", "configs/experiments/movingai_source_map_example.json")
    )
    base_config = load_json(base_path)
    registry, entries = _load_registry_entries(config)

    map_items = []
    for entry in entries:
        map_path = Path(str(entry["path"]))
        map_items.append({
            "name": str(entry["map_id"]),
            "map": {
                "source": "movingai",
                "category": str(entry["category"]),
                "map_name": map_path.name,
                # This extra field links the expanded case to its exact registry row.
                "registry_map_id": str(entry["map_id"]),
            },
        })

    batch_like = {
        "maps": map_items,
        "algorithm_pairs": config.get("algorithm_pairs") or [None],
        "seeds": config.get("seeds") or [None],
        "overrides": config.get("overrides", {}),
    }
    cases = expand_cases(batch_like, base_config)
    if not cases:
        raise ValueError("Verification config expanded to zero cases")

    # Keep the same validated single-run schema as the regular experiment path.
    for case in cases:
        ExperimentConfig._validate(case)
    return config, registry, entries, cases


def _scenario_id(map_id: str, map_fingerprint: str, case: dict[str, Any]) -> str:
    identity = {
        "map_id": map_id,
        "map_fingerprint": map_fingerprint,
        "scenario": case.get("scenario", {}),
        "algorithm_seed": case.get("simulation", {}).get("algorithm_seed"),
    }
    digest = hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest()[:16]
    return f"VFY_{digest}"


def _policy_identity(spec: dict[str, Any]) -> tuple[str, str | None, str]:
    raw_name = str(spec["name"]).strip().lower()
    canonical = canonical_algorithm_name(raw_name)
    handedness = spec.get("handedness") or handedness_from_alias(raw_name)
    return canonical, handedness, algorithm_result_label(canonical, handedness)


def _policy_runtime_config(policy: Any) -> dict[str, Any]:
    getter = getattr(policy, "get_config", None)
    if not callable(getter):
        return {}
    value = getter()
    if not isinstance(value, dict):
        return {}
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
        return value
    except (TypeError, ValueError):
        return {"repr": repr(value)}


def _base_row(index: int, case: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    map_path = Path(str(entry.get("path", "")))
    source = entry.get("source") or {}
    metrics = entry.get("metrics") or {}
    algo_a = case.get("algorithms", {}).get("agent_a", {})
    algo_b = case.get("algorithms", {}).get("agent_b", {})
    name_a, hand_a, label_a = _policy_identity(algo_a)
    name_b, hand_b, label_b = _policy_identity(algo_b)
    case_digest = hashlib.sha256(canonical_json(case).encode("utf-8")).hexdigest()[:6]
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    algorithm_seed = case.get("simulation", {}).get("algorithm_seed")
    seed_label = f"seed{algorithm_seed}" if algorithm_seed is not None else "noseed"
    return {
        "case_index": index,
        "case_name": case.get("experiment_name", ""),
        "run_id": f"run_{run_stamp}_{seed_label}_{case_digest}",
        "scenario_id": "",
        "map_id": entry.get("map_id", ""),
        "map_source": "movingai",
        "map_dataset": source.get("dataset", ""),
        "map_category": entry.get("category", ""),
        "map_name": map_path.name,
        "map_path": str(entry.get("path", "")),
        "map_width": entry.get("width", ""),
        "map_height": entry.get("height", ""),
        "map_free_cells": metrics.get("free_cells", ""),
        "map_blocked_cells": metrics.get("blocked_cells", ""),
        "map_effective_blocked_ratio": metrics.get("effective_blocked_ratio", ""),
        "map_connected_components_4": metrics.get("connected_components_4", ""),
        "map_sha256": entry.get("map_sha256", ""),
        "map_fingerprint": "",
        "agent_a_algorithm": label_a,
        "agent_a_algorithm_version": "",
        "agent_a_handedness": hand_a or "",
        "agent_a_heading": "",
        "agent_b_algorithm": label_b,
        "agent_b_algorithm_version": "",
        "agent_b_handedness": hand_b or "",
        "agent_b_heading": "",
        "start_seed": case.get("scenario", {}).get("start_seed", ""),
        "algorithm_seed": case.get("simulation", {}).get("algorithm_seed", ""),
        "agent_a_start": "",
        "agent_b_start": "",
        "initial_distance": "",
        "common_component_size_n": "",
        "two_n_steps": "",
        "max_steps": "",
        "steps": "",
        "steps_over_2n": "",
        "steps_over_2n_percent": "",
        "execution_status": "not_started",
        "status": "",
        "success": "",
        "final_distance": "",
        "agent_a_final_position": "",
        "agent_b_final_position": "",
        "elapsed_seconds": "",
        "started_at": "",
        "finished_at": "",
        "run_directory": "",
        "error": "",
    }


class _SummarySimulator(Simulator):
    _agent_class = VerificationAgent

    _sensor_index = {Action.UP: 1, Action.RIGHT: 2, Action.DOWN: 3, Action.LEFT: 4}

    def _advance_agent(self, agent, action, step):
        previous = agent.latest_observation
        if action is Action.WAIT:
            agent.wait_count += 1
        else:
            target = previous.cells[self._sensor_index[action]]
            if target.state is CellState.FREE:
                agent.position = target.position
                agent.move_count += 1
                agent._needs_sensing = target.position not in agent.visited_cells
                if agent._needs_sensing:
                    agent.visited_cells.add(target.position)
                agent.update_observation(self.environment.observe(
                    target.position, observer_id=agent.agent_id, step=step
                ))
                return
            if self.environment.is_in_bounds(target.position):
                agent.blocked_obstacle_count += 1
            else:
                agent.blocked_boundary_count += 1
        agent._new_cells = ()
        agent.latest_observation = LocalObservation(
            agent.agent_id, step, agent.position, previous.cells
        )

    def _summary_step(self):
        # Both actions are selected before either move. The immutable local
        # cross contains the same terrain used by resolve_joint_actions.
        a, b = self.agent_a, self.agent_b
        step = self.step_count
        action_a = self.algorithm_a.select_action(a.decision_view(step))
        action_b = self.algorithm_b.select_action(b.decision_view(step))
        self.step_count = step + 1
        self._advance_agent(a, action_a, self.step_count)
        self._advance_agent(b, action_b, self.step_count)
        status = check_rendezvous(a.position, b.position, self.environment)
        if status is not None or self.step_count >= self.max_steps:
            self.status = status or SimulationStatus.TIMEOUT
            self._finalize()

    def run(self):
        self.initialize()
        # These concrete policies return WAIT forever once complete. No
        # callbacks, recorder or historical snapshots are used by this runner.
        from algorithms.dfs import DepthFirstExplorationPolicy
        from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS
        from algorithms.greedy_frontier import GreedyFrontierExplorationPolicy
        from algorithms.info_frontier import InformationGainFrontierPolicy
        absorbing = {DepthFirstExplorationPolicy, ShortestBacktrackingDFS,
                     GreedyFrontierExplorationPolicy, InformationGainFrontierPolicy}
        can_skip = (type(self.algorithm_a) in absorbing and type(self.algorithm_b) in absorbing
                    and not self.retain_history and self.recorder is None)
        while not self.is_terminal:
            if can_skip and self.algorithm_a.is_complete and self.algorithm_b.is_complete:
                remaining = self.max_steps - self.step_count
                for agent in (self.agent_a, self.agent_b):
                    agent.wait_count += remaining
                    obs = agent.latest_observation
                    agent.latest_observation = LocalObservation(
                        obs.observer_id, self.max_steps, obs.center, obs.cells
                    )
                self.step_count = self.max_steps
                self.status = SimulationStatus.TIMEOUT
                self._finalize()
                break
            for _ in range(25000):
                if self.is_terminal:
                    break
                self._summary_step()
            if not self.is_terminal:
                print(f"    {self.step_count}/{self.max_steps} 步", flush=True)
        return self.summary()


def _run_case(
    index: int,
    case: dict[str, Any],
    entry: dict[str, Any],
    registry: MapRegistry,
    scenario_manager: ScenarioManager,
) -> dict[str, Any]:
    row = _base_row(index, case, entry)
    run_started = utc_now()
    try:
        map_id = str(entry["map_id"])
        grid_map = registry.load(map_id, verify_hash=True, copy=False)
        map_fingerprint = calculate_map_fingerprint(grid_map)
        row["map_fingerprint"] = map_fingerprint

        scenario_cfg = case.get("scenario", {})
        scenario = scenario_manager.create_scenario(
            grid_map,
            scenario_id=_scenario_id(map_id, map_fingerprint, case),
            map_id=map_id,
            map_source="movingai",
            map_path=registry.root / str(entry["path"]),
            start_seed=scenario_cfg.get("start_seed", 2026),
            map_seed=None,
            require_distinct_starts=bool(scenario_cfg.get("require_distinct_starts", True)),
            require_same_component=bool(scenario_cfg.get("require_same_component", True)),
            connectivity=int(scenario_cfg.get("connectivity", 4)),
            agent_a_start=scenario_cfg.get("agent_a_start"),
            agent_b_start=scenario_cfg.get("agent_b_start"),
            notes="In-memory verification scenario; not persisted to disk.",
            map_fingerprint=map_fingerprint,
        )
        row["scenario_id"] = scenario.scenario_id
        row["agent_a_start"] = json.dumps(list(scenario.agent_a_start), ensure_ascii=False)
        row["agent_b_start"] = json.dumps(list(scenario.agent_b_start), ensure_ascii=False)
        row["initial_distance"] = abs(scenario.agent_a_start[0] - scenario.agent_b_start[0]) + abs(
            scenario.agent_a_start[1] - scenario.agent_b_start[1]
        )

        from examples.run_experiment import _make_policy
        from algorithms.god_bfs import GodBFSPlanner

        algorithms_cfg = case["algorithms"]
        name_a = canonical_algorithm_name(str(algorithms_cfg["agent_a"]["name"]))
        name_b = canonical_algorithm_name(str(algorithms_cfg["agent_b"]["name"]))
        god_planner = None
        if name_a == "god" or name_b == "god":
            if name_a != "god" or name_b != "god":
                raise ValueError("GOD BFS requires both agents to use name='god'.")
            god_planner = GodBFSPlanner(
                grid_map, scenario.agent_a_start, scenario.agent_b_start
            )
        policy_a = _make_policy(
            algorithms_cfg["agent_a"], god_planner=god_planner, agent_id="A"
        )
        policy_b = _make_policy(
            algorithms_cfg["agent_b"], god_planner=god_planner, agent_id="B"
        )

        simulation_cfg = case.get("simulation", {})
        compact_policies = {"dfs", "short_dfs", "cut_dfs", "greedy", "info", "edge", "explore_edge"}
        simulator_type = _SummarySimulator if {name_a, name_b} <= compact_policies else Simulator
        simulator = simulator_type.from_scenario(
            grid_map,
            scenario,
            policy_a,
            policy_b,
            max_steps=simulation_cfg.get("max_steps", "2n"),
            algorithm_seed=simulation_cfg.get("algorithm_seed"),
            experiment_name=case.get("experiment_name", "verification"),
            recorder=None,
            verified_map_fingerprint=map_fingerprint,
            # Keep policy-required private memories, but never retain StepRecord history.
            retain_history=False,
        )
        summary = simulator.run()

        runtime_a = _policy_runtime_config(policy_a)
        runtime_b = _policy_runtime_config(policy_b)
        n = simulator.common_component_size
        two_n = 2 * n if n is not None else ""
        ratio = summary.steps / two_n if two_n else ""
        row.update({
            "agent_a_algorithm_version": runtime_a.get("version", ""),
            "agent_a_heading": runtime_a.get("initial_heading", ""),
            "agent_b_algorithm_version": runtime_b.get("version", ""),
            "agent_b_heading": runtime_b.get("initial_heading", ""),
            "common_component_size_n": n if n is not None else "",
            "two_n_steps": two_n,
            "max_steps": summary.max_steps,
            "steps": summary.steps,
            "steps_over_2n": ratio,
            "steps_over_2n_percent": ratio * 100 if ratio != "" else "",
            "execution_status": "completed",
            "status": summary.status.value,
            "success": summary.success,
            "final_distance": summary.final_distance,
            "agent_a_final_position": json.dumps(list(simulator.agent_a.position), ensure_ascii=False),
            "agent_b_final_position": json.dumps(list(simulator.agent_b.position), ensure_ascii=False),
            "elapsed_seconds": summary.elapsed_seconds,
            "started_at": summary.started_at,
            "finished_at": summary.finished_at,
        })
        for prefix, stats, runtime in (
            ("agent_a", summary.agent_a, runtime_a),
            ("agent_b", summary.agent_b, runtime_b),
        ):
            row.update({
                f"{prefix}_move_count": stats.get("move_count", ""),
                f"{prefix}_wait_count": stats.get("wait_count", ""),
                f"{prefix}_blocked_obstacle_count": stats.get("blocked_obstacle_count", ""),
                f"{prefix}_blocked_boundary_count": stats.get("blocked_boundary_count", ""),
                f"{prefix}_blocked_action_count": stats.get("blocked_action_count", ""),
                f"{prefix}_unique_visited_cells": stats.get("unique_visited_cells", ""),
                f"{prefix}_visited_cell_ratio": stats.get("visited_cell_ratio", ""),
                f"{prefix}_known_free_cells": stats.get("known_free_cells", ""),
                f"{prefix}_known_obstacle_cells": stats.get("known_obstacle_cells", ""),
                f"{prefix}_pruned_cell_count": runtime.get("pruned_cell_count", 0),
                f"{prefix}_prune_events": runtime.get("prune_events", 0),
            })
    except Exception as exc:  # Keep the remaining maps running after a case-level error.
        row.update({
            "execution_status": "error",
            "status": "execution_error",
            "success": "",
            "error": f"{type(exc).__name__}: {exc}",
            "started_at": run_started,
            "finished_at": utc_now(),
        })
    return row


def _known_outcome(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    return None


def _category_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    categories = sorted({str(row.get("map_category") or "unknown") for row in rows})
    result: dict[str, Any] = {}
    for category in categories:
        subset = [row for row in rows if str(row.get("map_category") or "unknown") == category]
        completed = [row for row in subset if row.get("execution_status") == "completed"]
        successes = sum(_known_outcome(row.get("success")) is True for row in completed)
        failures = sum(_known_outcome(row.get("success")) is False for row in completed)
        known = successes + failures
        success_steps = [float(row["steps"]) for row in completed if row.get("success") is True and row.get("steps") != ""]
        result[category] = {
            "case_count": len(subset),
            "completed_count": len(completed),
            "execution_error_count": len(subset) - len(completed),
            "success_count": successes,
            "failure_count": failures,
            "success_rate": successes / known if known else None,
            "mean_success_steps": statistics.fmean(success_steps) if success_steps else None,
        }
    return result


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _verification_fingerprint(cases: list[dict[str, Any]], entries: list[dict[str, Any]]) -> str:
    """Use the same batch fingerprint definition as the regular batch runner."""
    del entries  # Per-map content identity is recorded in each row's map_fingerprint.
    return fingerprint(sorted(canonical_json(case) for case in cases))


def _automatic_verification_name(
    cases: list[dict[str, Any]], *, timestamp: str, verification_fingerprint: str
) -> str:
    """Return the regular batch filename stem; the folder identifies verification."""
    filename = build_summary_filename(
        cases, timestamp=timestamp, batch_fingerprint=verification_fingerprint
    )
    return Path(filename).stem


def run_verification(config_path: str | Path) -> tuple[Path, Path]:
    config, registry, entries, cases = prepare_cases(config_path)
    output_dir = resolve_project_path(config.get("output_dir", "results/verification"))
    batch_started = utc_now()
    started_clock = time.perf_counter()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")

    batch_fingerprint = _verification_fingerprint(cases, entries)
    batch_name = _automatic_verification_name(
        cases, timestamp=timestamp, verification_fingerprint=batch_fingerprint
    )
    entries_by_id = {str(item["map_id"]): item for item in entries}
    scenario_manager = ScenarioManager(PROJECT_ROOT / "configs" / "scenarios")
    rows: list[dict[str, Any]] = []

    print("\n========== LIGHTWEIGHT MAP VERIFICATION ==========")
    print(f"批次：{batch_name}")
    print(f"地图数量：{len(entries)}")
    print(f"展开实验数：{len(cases)}")
    print(f"结果目录：{output_dir}")
    print("记录模式：仅内存仿真；不保存逐步轨迹、单次实验目录或场景文件。")

    for index, case in enumerate(cases, start=1):
        map_id = str(case["map"].get("registry_map_id", ""))
        entry = entries_by_id.get(map_id)
        if entry is None:
            raise ValueError(f"Expanded case refers to an unknown registry map: {map_id!r}")
        print(f"[{index}/{len(cases)}] {map_id} ({entry.get('category')}) ...", flush=True)
        row = _run_case(index, case, entry, registry, scenario_manager)
        rows.append(row)
        if row["execution_status"] == "completed":
            outcome = "SUCCESS" if row.get("success") is True else "FAILED"
            print(f"    {outcome}: steps={row.get('steps')} status={row.get('status')}")
        else:
            print(f"    ERROR: {row.get('error')}", file=sys.stderr)

    finished_at = utc_now()
    total_elapsed = time.perf_counter() - started_clock
    completed = [row for row in rows if row.get("execution_status") == "completed"]
    successes = sum(_known_outcome(row.get("success")) is True for row in completed)
    failures = sum(_known_outcome(row.get("success")) is False for row in completed)
    unknown = len(completed) - successes - failures
    execution_errors = len(rows) - len(completed)
    known_outcomes = successes + failures
    success_rate = successes / known_outcomes if known_outcomes else None
    success_steps = [float(row["steps"]) for row in completed if row.get("success") is True and row.get("steps") != ""]
    completed_steps = [float(row["steps"]) for row in completed if row.get("steps") != ""]
    elapsed_values = [float(row["elapsed_seconds"]) for row in completed if row.get("elapsed_seconds") != ""]
    batch_status = "completed_with_errors" if execution_errors else "completed"

    for row in rows:
        row.update({
            "batch_name": batch_name,
            "batch_fingerprint": batch_fingerprint,
            "batch_status": batch_status,
            "batch_execution_error_count": execution_errors,
            "batch_simulation_success_count": successes,
            "batch_simulation_failure_count": failures,
            "batch_simulation_unknown_count": unknown,
            "batch_simulation_success_rate": success_rate if success_rate is not None else "",
            "batch_started_at": batch_started,
            "batch_finished_at": finished_at,
        })

    output_dir.mkdir(parents=True, exist_ok=True)
    filename_stem = batch_name
    csv_path = output_dir / f"{filename_stem}.csv"
    json_path = output_dir / f"{filename_stem}_summary.json"

    report = {
        "batch_name": batch_name,
        "batch_fingerprint": batch_fingerprint,
        "batch_status": batch_status,
        "batch_started_at": batch_started,
        "batch_finished_at": finished_at,
        "batch_execution_error_count": execution_errors,
        "batch_simulation_success_count": successes,
        "batch_simulation_failure_count": failures,
        "batch_simulation_unknown_count": unknown,
        "batch_simulation_success_rate": success_rate,
        "total_elapsed_seconds": total_elapsed,
        "map_registry_path": str(registry.path),
        "active_map_count": len(entries),
        "expanded_case_count": len(cases),
        "completed_count": len(completed),
        "success_count": successes,
        "failure_count": failures,
        "unknown_outcome_count": unknown,
        "execution_error_count": execution_errors,
        "success_rate": success_rate,
        "mean_success_steps": statistics.fmean(success_steps) if success_steps else None,
        "median_success_steps": statistics.median(success_steps) if success_steps else None,
        "mean_completed_steps": statistics.fmean(completed_steps) if completed_steps else None,
        "mean_simulation_elapsed_seconds": statistics.fmean(elapsed_values) if elapsed_values else None,
        "category_summary": _category_summary(rows),
        "algorithm_pairs": config.get("algorithm_pairs", []),
        "seeds": config.get("seeds", []),
        "max_steps": cases[0].get("simulation", {}).get("max_steps", "2n"),
        "output_files": {
            "per_map_csv": csv_path.name,
            "aggregate_json": json_path.name,
        },
        "failed_cases": [
            {"case_index": row.get("case_index"), "map_id": row.get("map_id"), "error": row.get("error")}
            for row in rows if row.get("execution_status") == "error"
        ],
        "storage_policy": {
            "step_records_saved": False,
            "trajectory_files_saved": False,
            "per_run_directories_created": False,
            "scenario_files_saved": False,
            "map_snapshots_saved": False,
            "config_snapshots_saved": False,
            "only_final_csv_and_json_written": True,
        },
    }

    # Persist only the final per-map table and the aggregate report, after every
    # case has finished. No result/checkpoint file is opened during simulation.
    _write_csv(csv_path, rows)
    _write_json(json_path, report)

    print("\n========== VERIFICATION FINISHED ==========")
    if success_rate is None:
        summary_line = (
            f"地图/实验：{len(rows)} | 成功：{successes} | 失败：{failures} | "
            f"执行异常：{execution_errors} | 汇合成功率：N/A"
        )
    else:
        summary_line = (
            f"地图/实验：{len(rows)} | 成功：{successes} | 失败：{failures} | "
            f"执行异常：{execution_errors} | 汇合成功率：{success_rate * 100:.1f}%"
        )
    print(summary_line)
    print(f"逐地图汇总：{csv_path}")
    print(f"总体统计：{json_path}")
    print("本次仿真未保存任何逐步记录或单次实验过程文件。")
    return csv_path, json_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run all selected registry maps in memory and write only final verification summaries."
    )
    parser.add_argument(
        "--config", default=str(DEFAULT_CONFIG),
        help="Verification batch JSON config; relative paths resolve from the project root.",
    )
    parser.add_argument(
        "--list-only", action="store_true",
        help="Expand and list selected maps/cases without running simulations or writing files.",
    )
    args = parser.parse_args(argv)
    try:
        config, _registry, entries, cases = prepare_cases(args.config)
        if args.list_only:
            counts: dict[str, int] = {}
            for entry in entries:
                category = str(entry.get("category", "unknown"))
                counts[category] = counts.get(category, 0) + 1
            preview_fingerprint = _verification_fingerprint(cases, entries)
            preview_name = _automatic_verification_name(
                cases, timestamp="preview", verification_fingerprint=preview_fingerprint
            )
            print(f"自动生成的批次名称（预览）：{preview_name}")
            print(f"结果目录：{resolve_project_path(config.get('output_dir', 'results/verification'))}")
            print(f"地图数量：{len(entries)}")
            print(f"实验组合总数：{len(cases)}")
            print("地图分类：" + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())))
            print("前 10 组：")
            for index, case in enumerate(cases[:10], start=1):
                print(
                    f"{index:03d}. {case['map'].get('registry_map_id')} | "
                    f"{case['algorithms']['agent_a']['name']} vs {case['algorithms']['agent_b']['name']} | "
                    f"start_seed={case['scenario'].get('start_seed')} | "
                    f"algorithm_seed={case['simulation'].get('algorithm_seed')}"
                )
            print("--list-only 不会启动仿真，也不会生成结果文件。")
            return 0
        run_verification(args.config)
    except Exception as exc:
        print(f"验证批次无法启动：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
