from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ExperimentEntry:
    run_dir: Path
    metadata: dict[str, Any]
    summary: dict[str, Any]
    map_id: str
    map_group: str
    algorithm_pair: str
    status: str
    success: bool | None
    steps: int | None
    max_steps: int | None
    n: int | None
    ratio_2n: float | None
    elapsed: float | None
    seed: str
    scenario_seed: str
    params: str
    start_a: str
    start_b: str
    replayable: bool


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _first(*values):
    for value in values:
        if value is not None and value != "":
            return value
    return None


def _fmt_pos(value: Any) -> str:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return f"({value[0]},{value[1]})"
    return "-" if value is None else str(value)


def _algo_label(name: Any, cfg: Any) -> str:
    name = str(name or "未知").upper()
    cfg = cfg if isinstance(cfg, dict) else {}
    suffix = []
    hand = cfg.get("handedness")
    if hand in ("left", "right"):
        suffix.append("左手" if hand == "left" else "右手")
    if name in {"SCRIPTED_DEMO", "STATIC", "WAIT"}:
        action = cfg.get("action", "wait")
        suffix.append("静止" if action == "wait" else str(action))
    return name + ("/" + "/".join(suffix) if suffix else "")


def make_entry(run_dir: Path) -> ExperimentEntry:
    meta = _read_json(run_dir / "experiment_metadata.json")
    summary = _read_json(run_dir / "summary.json")
    conditions = meta.get("experiment_conditions") if isinstance(meta.get("experiment_conditions"), dict) else {}
    scenario = meta.get("scenario") if isinstance(meta.get("scenario"), dict) else {}
    cfg = meta.get("config") if isinstance(meta.get("config"), dict) else {}
    alg_cfg = cfg.get("algorithms") if isinstance(cfg.get("algorithms"), dict) else {}
    cfg_a = meta.get("algorithm_a_config") or alg_cfg.get("agent_a") or {}
    cfg_b = meta.get("algorithm_b_config") or alg_cfg.get("agent_b") or {}
    algo_a = _first(meta.get("algorithm_a"), conditions.get("algorithm_a"), alg_cfg.get("agent_a", {}).get("name") if isinstance(alg_cfg.get("agent_a"), dict) else None)
    algo_b = _first(meta.get("algorithm_b"), conditions.get("algorithm_b"), alg_cfg.get("agent_b", {}).get("name") if isinstance(alg_cfg.get("agent_b"), dict) else None)
    map_id = str(_first(meta.get("map_id"), scenario.get("map_id"), conditions.get("map_id"), run_dir.parent.name, "未知地图"))
    source = str(_first(meta.get("map_source"), scenario.get("map_source"), conditions.get("map_source"), "未知来源"))
    category = map_id.split("_")[0] if "_" in map_id else map_id.split("-")[0]
    map_group = f"{source} / {category}"
    status = str(_first(summary.get("status"), meta.get("status"), "未知"))
    success_raw = _first(summary.get("success"), meta.get("success"))
    success = success_raw if isinstance(success_raw, bool) else (status.startswith("success") if status.startswith("success") else None)
    steps_raw = _first(summary.get("steps"), meta.get("steps"))
    max_raw = _first(summary.get("max_steps"), meta.get("max_steps"), conditions.get("max_steps"))
    n_raw = _first(meta.get("common_component_size_n"), conditions.get("common_component_size_n"), scenario.get("common_component_size_n"))
    try: steps = int(steps_raw) if steps_raw is not None else None
    except (TypeError, ValueError): steps = None
    try: max_steps = int(max_raw) if max_raw is not None else None
    except (TypeError, ValueError): max_steps = None
    try: n = int(n_raw) if n_raw is not None else (max_steps // 2 if max_steps is not None and str(meta.get("step_limit_rule", "")).lower() == "2n" else None)
    except (TypeError, ValueError): n = None
    ratio = (steps / (2 * n)) if success is True and steps is not None and n is not None and n > 0 else None
    elapsed_raw = _first(summary.get("elapsed_seconds"), meta.get("elapsed_seconds"))
    try: elapsed = float(elapsed_raw) if elapsed_raw is not None else None
    except (TypeError, ValueError): elapsed = None
    seed_a = _first(meta.get("agent_a_algorithm_seed"), conditions.get("agent_a_algorithm_seed"), meta.get("algorithm_seed"), conditions.get("algorithm_seed"))
    seed_b = _first(meta.get("agent_b_algorithm_seed"), conditions.get("agent_b_algorithm_seed"), meta.get("algorithm_seed"), conditions.get("algorithm_seed"))
    seed = f"A:{seed_a if seed_a is not None else '-'}/B:{seed_b if seed_b is not None else '-'}"
    scenario_seed = str(_first(scenario.get("start_seed"), conditions.get("start_seed"), meta.get("start_seed"), "-"))
    def _cfg_desc(c):
        c = c if isinstance(c, dict) else {}
        bits = []
        if c.get("handedness"): bits.append("左手" if c["handedness"] == "left" else ("右手" if c["handedness"] == "right" else str(c["handedness"])))
        if c.get("initial_heading"): bits.append("朝向" + str(c["initial_heading"]))
        if c.get("action"): bits.append("动作" + str(c["action"]))
        if c.get("branch_order"): bits.append("分支" + str(c["branch_order"]))
        if c.get("wall_following"): bits.append("贴墙" + str(c["wall_following"]))
        return "/".join(bits)
    params = f"A[{_cfg_desc(cfg_a) or '-'}] B[{_cfg_desc(cfg_b) or '-'}] 规则={meta.get('step_limit_rule', conditions.get('step_limit_rule', '-'))}"
    start_a = _first(meta.get("agent_a_start"), scenario.get("agent_a_start"), conditions.get("agent_a_start"))
    start_b = _first(meta.get("agent_b_start"), scenario.get("agent_b_start"), conditions.get("agent_b_start"))
    pair = f"{_algo_label(algo_a, cfg_a)}  vs  {_algo_label(algo_b, cfg_b)}"
    has_map = any((run_dir / name).is_file() for name in ("map_snapshot.map", "map.map"))
    replayable = has_map and (run_dir / "steps.jsonl").is_file()
    return ExperimentEntry(run_dir, meta, summary, map_id, map_group, pair, status, success, steps, max_steps, n, ratio, elapsed, seed, scenario_seed, params, _fmt_pos(start_a), _fmt_pos(start_b), replayable)


def scan_experiment_root(root: str | Path) -> tuple[list[ExperimentEntry], list[str]]:
    root = Path(root).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)
    entries: list[ExperimentEntry] = []
    warnings: list[str] = []
    excluded = {".git", "__pycache__", ".venv", "venv", "node_modules", "dist", "build", ".pytest_cache"}
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in excluded and not d.startswith("."))
        names = set(files)
        if "experiment_metadata.json" in names or "summary.json" in names:
            folder = Path(current).resolve()
            try:
                entry = make_entry(folder)
                entries.append(entry)
                dirs[:] = []
                if not entry.replayable:
                    warnings.append(f"{folder}: 缺少地图快照或 steps.jsonl，已列入实验库但不能回放")
            except Exception as exc:
                warnings.append(f"{folder}: 读取失败：{exc}")
                dirs[:] = []
    entries.sort(key=lambda e: (e.map_group.lower(), e.map_id.lower(), e.algorithm_pair.lower(), str(e.run_dir).lower()))
    return entries, warnings
