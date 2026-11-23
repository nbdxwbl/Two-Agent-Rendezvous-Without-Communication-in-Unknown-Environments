"""Config-driven, sequential batch runner for dual-agent experiments.

Run from the project root:
    python -m tools.batch_experiment_manager --config configs/batches/example_batch.json

No checkpoint/resume state is written. Each case calls the existing single-run
entry point, and one CSV summary is written after the batch finishes.
"""
from __future__ import annotations

import argparse
import copy
import csv
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import re
import sys
import tempfile
from contextlib import ExitStack
from typing import Any

from algorithms.names import algorithm_result_label

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SUMMARY_ROOT = PROJECT_ROOT / "results" / "batch_summaries"

SUMMARY_FIELDS = [
    "batch_name", "batch_fingerprint", "batch_status", "batch_execution_error_count",
    "batch_simulation_success_count", "batch_simulation_failure_count",
    "batch_simulation_unknown_count", "batch_simulation_success_rate",
    "batch_started_at", "batch_finished_at", "case_index", "case_name",
    "run_id", "map_source", "map_category", "map_name", "map_fingerprint", "map_width", "map_height",
    "map_free_cells", "map_effective_blocked_ratio", "agent_a_algorithm",
    "agent_a_handedness", "agent_a_heading", "agent_b_algorithm",
    "agent_b_handedness", "agent_b_heading", "agent_a_pruned_cell_count",
    "agent_b_pruned_cell_count", "agent_a_prune_events", "agent_b_prune_events",
    "start_seed", "algorithm_seed",
    "agent_a_start", "agent_b_start", "initial_distance", "common_component_size_n",
    "two_n_steps", "max_steps", "steps", "steps_over_2n", "steps_over_2n_percent",
    "execution_status", "status", "success", "final_distance", "elapsed_seconds", "started_at", "finished_at",
    "run_directory", "error",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def safe_name(value: str, max_length: int = 80) -> str:
    value = re.sub(r"[^\w.-]+", "_", str(value).strip(), flags=re.UNICODE)
    value = re.sub(r"_+", "_", value).strip("._-")
    return value[:max_length] or "batch"


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取 JSON 配置 {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"配置根节点必须是 JSON 对象：{path}")
    return data


def resolve_project_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def expand_cases(batch: dict[str, Any], base_config: dict[str, Any]) -> list[dict[str, Any]]:
    """Expand maps × algorithm_pairs × seeds, with per-item and common overrides."""
    maps = batch.get("maps") or [None]
    pairs = batch.get("algorithm_pairs") or [None]
    seeds = batch.get("seeds") or [None]
    for label, values in (("maps", maps), ("algorithm_pairs", pairs), ("seeds", seeds)):
        if not isinstance(values, list) or not values:
            raise ValueError(f"批量配置 {label} 必须是非空列表")
    common = batch.get("overrides", {})
    if not isinstance(common, dict):
        raise ValueError("overrides 必须是 JSON 对象")

    cases: list[dict[str, Any]] = []
    for map_item, pair_item, seed_item in itertools.product(maps, pairs, seeds):
        config = copy.deepcopy(base_config)
        config = deep_merge(config, common)
        case_labels: list[str] = []

        if map_item is not None:
            if not isinstance(map_item, dict):
                raise ValueError("maps 中每一项必须是 JSON 对象")
            map_patch = map_item.get("map", {k: v for k, v in map_item.items() if k not in {"name", "overrides"}})
            if not isinstance(map_patch, dict):
                raise ValueError("maps[].map 必须是 JSON 对象")
            config["map"] = deep_merge(config.get("map", {}), map_patch)
            if map_item.get("overrides"):
                config = deep_merge(config, map_item["overrides"])
            # Case labels are derived from the actual map configuration; optional
            # hand-written display names must not affect experiment identity.
            map_name = config["map"].get("map_name") or config["map"].get("name")
            if not map_name and config["map"].get("width") and config["map"].get("height"):
                map_name = f"generated_{config['map']['width']}x{config['map']['height']}"
            case_labels.append(Path(str(map_name or "map")).stem)

        if pair_item is not None:
            if not isinstance(pair_item, dict):
                raise ValueError("algorithm_pairs 中每一项必须是 JSON 对象")
            pair_patch = pair_item.get("algorithms")
            if pair_patch is None:
                pair_patch = {"agent_a": pair_item.get("agent_a"), "agent_b": pair_item.get("agent_b")}
            if not isinstance(pair_patch, dict) or not isinstance(pair_patch.get("agent_a"), dict) or not isinstance(pair_patch.get("agent_b"), dict):
                raise ValueError("每个 algorithm_pair 必须提供 agent_a 和 agent_b 算法配置")
            config["algorithms"] = copy.deepcopy(pair_patch)
            if pair_item.get("overrides"):
                config = deep_merge(config, pair_item["overrides"])
            case_labels.append("algorithm_pair")

        if seed_item is not None:
            if isinstance(seed_item, int) and not isinstance(seed_item, bool):
                seed_item = {"start_seed": seed_item, "algorithm_seed": seed_item}
            if not isinstance(seed_item, dict):
                raise ValueError("seeds 中每一项必须是整数或 JSON 对象")
            scenario_patch = {}
            simulation_patch = {}
            if "start_seed" in seed_item:
                scenario_patch["start_seed"] = seed_item["start_seed"]
            if "algorithm_seed" in seed_item:
                simulation_patch["algorithm_seed"] = seed_item["algorithm_seed"]
            scenario_patch.update(seed_item.get("scenario", {}))
            simulation_patch.update(seed_item.get("simulation", {}))
            config["scenario"] = deep_merge(config.get("scenario", {}), scenario_patch)
            config["simulation"] = deep_merge(config.get("simulation", {}), simulation_patch)
            if seed_item.get("overrides"):
                config = deep_merge(config, seed_item["overrides"])
            # Derive the seed token from effective seed values. Optional labels
            # in JSON are intentionally ignored to keep naming automatic.
            case_labels.append(
                f"s{config.get('scenario', {}).get('start_seed', 'na')}"
                f"_a{config.get('simulation', {}).get('algorithm_seed', 'na')}"
            )

        def policy_label(spec):
            return algorithm_result_label(spec['name'], spec.get('handedness'))
        pair_label = '__'.join(policy_label(config['algorithms'][agent]) for agent in ('agent_a', 'agent_b'))
        case_labels = [pair_label if label == 'algorithm_pair' else label for label in case_labels]
        config["experiment_name"] = safe_name("_".join(case_labels) or f"case_{len(cases) + 1}")
        # Validate the final single-run configuration with the project's own validator.
        from experiments.experiment_config import ExperimentConfig
        ExperimentConfig._validate(config)
        cases.append(config)
    return cases


def _get_nested(data: dict[str, Any], *keys: str, default: Any = "") -> Any:
    value: Any = data
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            return default
        value = value[key]
    return value


def _parse_success_value(value: Any) -> bool | None:
    """Parse a recorded simulation outcome without conflating it with runner status."""
    if isinstance(value, bool):
        return value
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "success"}:
            return True
        if normalized in {"false", "0", "no", "failed", "failure"}:
            return False
    return None


def _batch_outcome_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Count execution errors separately from actual rendezvous outcomes."""
    counts = {
        "execution_errors": 0,
        "simulation_successes": 0,
        "simulation_failures": 0,
        "simulation_unknown": 0,
    }
    for row in rows:
        if row.get("error") or row.get("execution_status") in {"error", "incomplete", "not_started"}:
            counts["execution_errors"] += 1
            continue
        success = _parse_success_value(row.get("success"))
        if success is None:
            status = str(row.get("status") or "").strip().lower()
            if status.startswith("success_"):
                success = True
            elif status in {"timeout", "unreachable", "failed", "failure"}:
                success = False
        if success is True:
            counts["simulation_successes"] += 1
        elif success is False:
            counts["simulation_failures"] += 1
        else:
            counts["simulation_unknown"] += 1
    return counts


def row_from_result(index: int, config: dict[str, Any], run_dir: Path | None, error: str | None) -> tuple[dict[str, Any], Any]:
    metadata: dict[str, Any] = {}
    summary: dict[str, Any] = {}
    if run_dir is not None:
        metadata_path = run_dir / "experiment_metadata.json"
        summary_path = run_dir / "summary.json"
        if metadata_path.is_file():
            metadata = load_json(metadata_path)
        if summary_path.is_file():
            summary = load_json(summary_path)

    map_cfg = config.get("map", {})
    scenario_cfg = config.get("scenario", {})
    algo_a = config.get("algorithms", {}).get("agent_a", {})
    algo_b = config.get("algorithms", {}).get("agent_b", {})
    n = metadata.get("common_component_size_n")
    two_n = 2 * int(n) if n is not None else ""
    steps = summary.get("steps", metadata.get("steps", ""))
    ratio = (float(steps) / two_n) if two_n and steps != "" else ""
    runtime_a = metadata.get("algorithm_a_runtime_config") or metadata.get("algorithm_a_config") or {}
    runtime_b = metadata.get("algorithm_b_runtime_config") or metadata.get("algorithm_b_config") or {}
    heading_a = metadata.get("agent_a_heading") or runtime_a.get("initial_heading", "")
    heading_b = metadata.get("agent_b_heading") or runtime_b.get("initial_heading", "")
    row = {
        "case_index": index,
        "case_name": config.get("experiment_name", ""),
        "run_id": metadata.get("run_id", ""),
        "map_source": map_cfg.get("source", ""),
        "map_category": map_cfg.get("category", ""),
        "map_name": map_cfg.get("map_name", map_cfg.get("name", "")),
        "map_fingerprint": metadata.get("map_fingerprint", ""),
        "map_width": metadata.get("map_width", map_cfg.get("width", "")),
        "map_height": metadata.get("map_height", map_cfg.get("height", "")),
        "map_free_cells": metadata.get("map_free_cells", ""),
        "map_effective_blocked_ratio": (1 - metadata.get("map_free_cells", 0) / (metadata.get("map_width", 0) * metadata.get("map_height", 0))) if metadata.get("map_width") and metadata.get("map_height") else "",
        "agent_a_algorithm": algorithm_result_label(
            metadata.get("algorithm_a") or algo_a.get("name", ""), algo_a.get("handedness")
        ),
        "agent_a_handedness": algo_a.get("handedness", ""),
        "agent_a_heading": heading_a,
        "agent_b_algorithm": algorithm_result_label(
            metadata.get("algorithm_b") or algo_b.get("name", ""), algo_b.get("handedness")
        ),
        "agent_b_handedness": algo_b.get("handedness", ""),
        "agent_b_heading": heading_b,
        "agent_a_pruned_cell_count": runtime_a.get("pruned_cell_count", 0),
        "agent_b_pruned_cell_count": runtime_b.get("pruned_cell_count", 0),
        "agent_a_prune_events": runtime_a.get("prune_events", 0),
        "agent_b_prune_events": runtime_b.get("prune_events", 0),
        "start_seed": scenario_cfg.get("start_seed", ""),
        "algorithm_seed": _get_nested(config, "simulation", "algorithm_seed", default=""),
        "agent_a_start": json.dumps(metadata.get("agent_a_start", ""), ensure_ascii=False),
        "agent_b_start": json.dumps(metadata.get("agent_b_start", ""), ensure_ascii=False),
        "initial_distance": metadata.get("initial_distance", ""),
        "common_component_size_n": n if n is not None else "",
        "two_n_steps": two_n,
        "max_steps": summary.get("max_steps", metadata.get("max_steps", "")),
        "steps": steps,
        "steps_over_2n": ratio,
        "steps_over_2n_percent": ratio * 100 if ratio != "" else "",
        "execution_status": ("error" if error else "completed" if summary else "incomplete" if metadata else "not_started"),
        "status": summary.get("status", metadata.get("status", "error" if error else "")),
        "success": summary.get("success", metadata.get("success", "")),
        "final_distance": summary.get("final_distance", metadata.get("final_distance", "")),
        "elapsed_seconds": summary.get("elapsed_seconds", metadata.get("elapsed_seconds", "")),
        "started_at": summary.get("started_at", metadata.get("created_at", "")),
        "finished_at": summary.get("finished_at", metadata.get("finished_at", "")),
        "run_directory": str(run_dir) if run_dir else "",
        "error": error or "",
    }
    identity = metadata.get("experiment_conditions") or config
    return row, identity


def _stable_result_signature(rows: list[dict[str, Any]]) -> str:
    ignored = {"batch_name", "batch_fingerprint", "batch_status", "run_id", "started_at", "finished_at", "elapsed_seconds", "run_directory", "case_index"}
    stable_rows = []
    for row in rows:
        stable_rows.append({k: v for k, v in row.items() if k not in ignored})
    stable_rows.sort(key=lambda r: canonical_json({k: r.get(k) for k in ("map_name", "agent_a_algorithm", "agent_b_algorithm", "start_seed", "algorithm_seed", "case_name")}))
    return fingerprint(stable_rows)


def _unique_values(values: list[Any]) -> list[Any]:
    """Return distinct values in first-seen order, including JSON-safe nulls."""
    result: list[Any] = []
    seen: set[str] = set()
    for value in values:
        key = canonical_json(value)
        if key not in seen:
            seen.add(key)
            result.append(value)
    return result


def _policy_pair_label(config: dict[str, Any]) -> str:
    algorithms = config.get("algorithms", {})
    labels = []
    for agent in ("agent_a", "agent_b"):
        spec = algorithms.get(agent, {})
        name = str(spec.get("name", "unknown"))
        label = algorithm_result_label(name, spec.get("handedness"))
        labels.append(label)
    return "_vs_".join(labels)


def _map_label(config: dict[str, Any]) -> str:
    map_cfg = config.get("map", {})
    map_name = map_cfg.get("map_name") or map_cfg.get("name")
    if map_name:
        return Path(str(map_name)).stem
    if map_cfg.get("width") and map_cfg.get("height"):
        return f"generated_{map_cfg['width']}x{map_cfg['height']}"
    return str(map_cfg.get("source") or "map")


def _seed_range(values: list[Any]) -> str:
    non_null = [value for value in _unique_values(values) if value is not None]
    if not non_null:
        return "na"
    if len(non_null) == 1:
        return str(non_null[0])
    if all(isinstance(value, int) and not isinstance(value, bool) for value in non_null):
        ordered = sorted(non_null)
        if ordered == list(range(ordered[0], ordered[-1] + 1)):
            return f"{ordered[0]}-{ordered[-1]}"
    return f"{len(non_null)}values"


def build_summary_filename(
    cases: list[dict[str, Any]], *, timestamp: str, batch_fingerprint: str
) -> str:
    """Build a readable CSV filename from the final, merged experiment cases.

    The fingerprint keeps the name unique for every complete parameter matrix;
    the readable tokens make the most important comparison dimensions visible
    without opening the summary file.
    """
    algorithm_pairs = _unique_values([_policy_pair_label(case) for case in cases])
    maps = _unique_values([_map_label(case) for case in cases])

    def compact(values: list[Any], multiple_label: str, *, limit: int = 2) -> str:
        if len(values) == 1:
            return safe_name(str(values[0]), max_length=48)
        if len(values) <= limit:
            return "_vs_".join(safe_name(str(value), max_length=32) for value in values)
        return f"{len(values)}{multiple_label}"

    start_seeds = _seed_range([
        _get_nested(case, "scenario", "start_seed", default=None) for case in cases
    ])
    algorithm_seeds = _seed_range([
        _get_nested(case, "simulation", "algorithm_seed", default=None) for case in cases
    ])
    step_limits = _unique_values([
        _get_nested(case, "simulation", "max_steps", default="2n") for case in cases
    ])
    step_label = compact(step_limits, "step_limits", limit=1)
    if len(step_limits) == 1:
        step_label = safe_name(str(step_limits[0]), max_length=24)

    parts = [
        "batch",
        compact(algorithm_pairs, "algorithm_pairs"),
        compact(maps, "maps"),
        f"ss{start_seeds}",
        f"as{algorithm_seeds}",
        f"steps{step_label}",
        f"{len(cases)}cases",
    ]
    readable_prefix = safe_name("_".join(parts), max_length=132)
    return f"{readable_prefix}_{timestamp}_{batch_fingerprint[:8]}.csv"


def write_summary(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def run_batch(batch_config_path: str | Path) -> Path:
    batch_path = resolve_project_path(batch_config_path)
    batch = load_json(batch_path)
    base_path = resolve_project_path(batch.get("base_config", "configs/experiments/default_experiment.json"))
    base_config = load_json(base_path)
    cases = expand_cases(batch, base_config)
    if not cases:
        raise ValueError("批量实验没有生成任何实验组合")

    summary_root = resolve_project_path(batch.get("summary_root_dir", "results/batch_summaries"))
    summary_root.mkdir(parents=True, exist_ok=True)
    batch_started = utc_now()
    batch_fingerprint = fingerprint(sorted(canonical_json(case) for case in cases))
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    output = summary_root / build_summary_filename(
        cases, timestamp=timestamp, batch_fingerprint=batch_fingerprint
    )
    # The batch/project name is fully automatic and uniquely tied to the
    # expanded parameter matrix, run timestamp, and fingerprint.
    batch_name = output.stem
    rows: list[dict[str, Any]] = []
    print("\n========== BATCH EXPERIMENT MANAGER ==========")
    print(f"批次：{batch_name}")
    print(f"实验总数：{len(cases)}")
    print(f"汇总目录：{summary_root}")
    print(f"汇总表：{output}")

    # The requested batch summary itself is written incrementally. This is not
    # a checkpoint: it stores completed result rows only and is never used to
    # resume. It adds no per-step work to the simulator.
    from examples.run_experiment import run_from_config
    # A batch may execute hundreds or thousands of runs under the same result
    # root. Rewriting the complete experiment JSON/CSV index both when each run
    # starts and finishes makes index I/O grow quadratically with run count.
    # Defer the derived index per distinct output root and rebuild it once at
    # the end; each run's metadata and step files are still saved immediately.
    from experiments.run_manager import SimulationRunManager

    result_roots = set()
    for case in cases:
        output_cfg = case.get("output", {})
        if not isinstance(output_cfg, dict):
            output_cfg = {}
        result_roots.add(
            resolve_project_path(output_cfg.get("root_dir", "results/experiments"))
        )

    with ExitStack() as index_batch_stack:
        for result_root in sorted(result_roots, key=lambda item: str(item)):
            index_batch_stack.enter_context(
                SimulationRunManager(result_root).defer_index_updates()
            )

        with output.open("w", newline="", encoding="utf-8-sig") as summary_handle:
            writer = csv.DictWriter(summary_handle, fieldnames=SUMMARY_FIELDS, extrasaction="ignore")
            writer.writeheader()
            summary_handle.flush()
            # Temporary configs are removed automatically. No checkpoint/resume files are created.
            with tempfile.TemporaryDirectory(prefix="dualagent_batch_") as temp_dir:
                temp_root = Path(temp_dir)
                for index, case in enumerate(cases, start=1):
                    temp_config = temp_root / f"case_{index:05d}.json"
                    temp_config.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    run_started = utc_now()
                    run_dir: Path | None = None
                    error: str | None = None
                    print(f"\n[{index}/{len(cases)}] {case['experiment_name']}")
                    try:
                        run_dir = Path(run_from_config(temp_config))
                    except Exception as exc:  # Continue with later cases; record the failure in the batch table.
                        error = f"{type(exc).__name__}: {exc}"
                        print(f"本组失败：{error}", file=sys.stderr)
                    row, _ = row_from_result(index, case, run_dir, error)
                    if not row.get("started_at"):
                        row["started_at"] = run_started
                    if not row.get("finished_at"):
                        row["finished_at"] = utc_now()
                    row.update({
                        "batch_name": batch_name,
                        "batch_fingerprint": batch_fingerprint,
                        "batch_status": "running",
                        "batch_started_at": batch_started,
                        "batch_finished_at": "",
                    })
                    rows.append(row)
                    writer.writerow(row)
                    summary_handle.flush()
    batch_finished = utc_now()
    outcome_counts = _batch_outcome_counts(rows)
    batch_status = "completed_with_errors" if outcome_counts["execution_errors"] else "completed"
    known_outcomes = outcome_counts["simulation_successes"] + outcome_counts["simulation_failures"]
    success_rate = (outcome_counts["simulation_successes"] / known_outcomes) if known_outcomes else ""
    for row in rows:
        row["batch_status"] = batch_status
        row["batch_execution_error_count"] = outcome_counts["execution_errors"]
        row["batch_simulation_success_count"] = outcome_counts["simulation_successes"]
        row["batch_simulation_failure_count"] = outcome_counts["simulation_failures"]
        row["batch_simulation_unknown_count"] = outcome_counts["simulation_unknown"]
        row["batch_simulation_success_rate"] = success_rate
        row["batch_finished_at"] = batch_finished
    # Finalize the same CSV in place; no second summary file is created.
    write_summary(output, rows)
    print("\n========== BATCH FINISHED ==========")
    recorded = outcome_counts["simulation_successes"] + outcome_counts["simulation_failures"]
    rate_text = f"{success_rate * 100:.1f}%" if success_rate != "" else "N/A"
    print(
        f"实验总数：{len(rows)} | 仿真结果已记录：{recorded} | "
        f"实际汇合成功：{outcome_counts['simulation_successes']} | "
        f"实际汇合失败：{outcome_counts['simulation_failures']} | "
        f"已知仿真结果成功率：{rate_text} | "
        f"结果未知：{outcome_counts['simulation_unknown']} | "
        f"程序执行异常：{outcome_counts['execution_errors']}"
    )
    print(f"批次指纹：{batch_fingerprint}")
    print(f"汇总表：{output}")
    print("未启用断点续跑；没有创建 checkpoint 文件。批次汇总 CSV 在每组结束后追加一行。")
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按 JSON 参数矩阵串行运行双智能体实验，并生成一份批次汇总 CSV。")
    parser.add_argument("--config", required=True, help="批量实验 JSON 配置，路径相对于项目根目录。")
    parser.add_argument("--list-only", action="store_true", help="只展开并显示实验组合数量，不运行实验、不生成文件。")
    args = parser.parse_args(argv)
    try:
        if args.list_only:
            batch_path = resolve_project_path(args.config)
            batch = load_json(batch_path)
            base_path = resolve_project_path(batch.get("base_config", "configs/experiments/default_experiment.json"))
            cases = expand_cases(batch, load_json(base_path))
            preview_fingerprint = fingerprint(sorted(canonical_json(case) for case in cases))
            preview_name = Path(build_summary_filename(
                cases, timestamp="preview", batch_fingerprint=preview_fingerprint
            )).stem
            print(f"自动生成的批次名称（预览）：{preview_name}")
            print(f"预计实验数量：{len(cases)}")
            for i, case in enumerate(cases, 1):
                print(f"{i:03d}. {case['experiment_name']} | {case['map'].get('map_name', 'generated')} | "
                      f"{case['algorithms']['agent_a']['name']} vs {case['algorithms']['agent_b']['name']} | "
                      f"start_seed={case['scenario'].get('start_seed')} | algorithm_seed={case['simulation'].get('algorithm_seed')}")
            return 0
        run_batch(args.config)
    except Exception as exc:
        print(f"批量实验无法启动：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
