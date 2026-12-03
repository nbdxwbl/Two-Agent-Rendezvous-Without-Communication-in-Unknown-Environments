"""GOD BFS optimal-step baseline import, matching and persistence."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_MOVEMENT_RULE = "four-neighbor"
# Current simulator model v1.1 uses same-cell or Manhattan-distance-one rendezvous.
DEFAULT_RENDEZVOUS_RULE = "same-cell-or-manhattan-1"
GOD_ALGORITHM_IDS = {"god", "god_bfs", "god_bfs_oracle"}

FIELDS = [
    "baseline_id", "map_fingerprint", "map_name", "map_width", "map_height",
    "agent_a_start", "agent_b_start", "god_optimal_steps", "rendezvous_pair",
    "movement_rule", "rendezvous_rule", "model_version", "source_run_id", "source_path",
]


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _position(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            value = parsed
        except json.JSONDecodeError:
            pass
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        try:
            return json.dumps([int(value[0]), int(value[1])], separators=(",", ":"))
        except (TypeError, ValueError):
            return ""
    return ""


def _json_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _first_nonempty(*values: Any) -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return None


def is_god_algorithm(value: Any) -> bool:
    """Accept canonical GOD IDs and handedness-decorated IDs such as god_R/god_L."""
    text = str(value or "").strip().lower()
    if not text:
        return False
    text = re.sub(r"\s*\((?:left|right|l|r)\)\s*$", "", text)
    text = re.sub(r"(?:[_\-](?:left|right|l|r)|\s+(?:left|right))$", "", text)
    return text in GOD_ALGORITHM_IDS


def _positive_int(value: Any) -> int | None:
    try:
        number = int(value)
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


def _canonical_rule(value: Any, default: str, aliases: dict[str, str]) -> str:
    text = str(value or default).strip().lower().replace("_", "-")
    compact = " ".join(text.split())
    return aliases.get(compact, aliases.get(text, compact))


def baseline_key(row: dict[str, Any]) -> tuple[str, str, str, str, str] | None:
    map_hash = str(row.get("map_fingerprint") or "").strip()
    a = _position(row.get("agent_a_start"))
    b = _position(row.get("agent_b_start"))
    assumptions = _json_dict(row.get("model_assumptions"))
    movement = _canonical_rule(_first_nonempty(row.get("movement_rule"), assumptions.get("movement")), DEFAULT_MOVEMENT_RULE, {
        "four-neighbor": "four-neighbor", "four neighbor": "four-neighbor",
        "4-neighbor": "four-neighbor", "orthogonal": "four-neighbor",
    })
    rendezvous = _canonical_rule(_first_nonempty(row.get("rendezvous_rule"), assumptions.get("rendezvous")), DEFAULT_RENDEZVOUS_RULE, {
        "same-cell-or-manhattan-1": "same-cell-or-manhattan-1",
        "same cell or manhattan distance one": "same-cell-or-manhattan-1",
        "same cell or manhattan distance 1": "same-cell-or-manhattan-1",
        "same-cell-or-orthogonal-or-clear-diagonal": "same-cell-or-orthogonal-or-clear-diagonal",
        "same cell, orthogonal neighbor, or clear diagonal (both side cells traversable)": "same-cell-or-orthogonal-or-clear-diagonal",
        "same cell, orthogonal neighbor, or clear diagonal": "same-cell-or-orthogonal-or-clear-diagonal",
        "same cell or orthogonal neighbor or clear diagonal": "same-cell-or-orthogonal-or-clear-diagonal",
        "same cell or orthogonal neighbor": "same-cell-or-manhattan-1",
    })
    if not map_hash or not a or not b:
        return None
    return map_hash, a, b, movement, rendezvous


def _extract_from_run(run_dir: Path) -> tuple[dict[str, Any] | None, str | None]:
    meta = _read_json(run_dir / "experiment_metadata.json")
    summary = _read_json(run_dir / "summary.json")
    if not meta:
        return None, f"元数据无法读取：{run_dir}"
    run_status = str(summary.get("status", meta.get("status", ""))).lower()
    run_success = summary.get("success", meta.get("success"))
    if not (run_status.startswith("success") or run_success is True or str(run_success).lower() in {"true", "1", "yes"}):
        return None, f"GOD Run 未明确成功，跳过：{run_dir}"
    name_a = meta.get("algorithm_a") or meta.get("agent_a_algorithm")
    name_b = meta.get("algorithm_b") or meta.get("agent_b_algorithm")
    if not is_god_algorithm(name_a) or not is_god_algorithm(name_b):
        return None, None
    cfg_a = meta.get("algorithm_a_config") if isinstance(meta.get("algorithm_a_config"), dict) else {}
    cfg_b = meta.get("algorithm_b_config") if isinstance(meta.get("algorithm_b_config"), dict) else {}
    opt_a = _positive_int(cfg_a.get("optimal_joint_rendezvous_steps"))
    opt_b = _positive_int(cfg_b.get("optimal_joint_rendezvous_steps"))
    summary_steps = _positive_int(summary.get("steps", meta.get("steps")))
    if opt_a and opt_b and opt_a != opt_b:
        return None, f"A/B GOD 最优步数不一致，跳过：{run_dir}"
    optimal = opt_a or opt_b or summary_steps
    if optimal is None:
        return None, f"缺少 GOD 最优步数，跳过：{run_dir}"
    if summary_steps is not None and summary_steps != optimal:
        return None, f"GOD 实际步数与规划最优步数不一致（{summary_steps}/{optimal}），跳过：{run_dir}"
    assumptions = meta.get("model_assumptions") if isinstance(meta.get("model_assumptions"), dict) else {}
    route = cfg_a.get("rendezvous_pair") or cfg_b.get("rendezvous_pair") or ""
    row = {
        "baseline_id": str(meta.get("run_id") or run_dir.name),
        "map_fingerprint": meta.get("map_fingerprint", ""),
        "map_name": meta.get("map_id") or meta.get("map_name", ""),
        "map_width": meta.get("map_width", ""), "map_height": meta.get("map_height", ""),
        "agent_a_start": _position(meta.get("agent_a_start")),
        "agent_b_start": _position(meta.get("agent_b_start")),
        "god_optimal_steps": optimal,
        "rendezvous_pair": json.dumps(route, ensure_ascii=False) if isinstance(route, (list, tuple)) else route,
        "movement_rule": assumptions.get("movement", "four-neighbor"),
        "rendezvous_rule": assumptions.get("rendezvous", "same-cell-or-Manhattan-1"),
        "model_version": meta.get("model_version", ""),
        "source_run_id": meta.get("run_id", ""), "source_path": str(run_dir.resolve()),
    }
    if baseline_key(row) is None:
        return None, f"缺少地图指纹或双方初始坐标，无法安全匹配：{run_dir}"
    return row, None


def read_god_baselines_from_folder(root: str | Path) -> tuple[list[dict[str, Any]], list[str]]:
    root = Path(root).expanduser().resolve()
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    if not root.is_dir():
        return [], [f"GOD 实验目录不存在：{root}"]
    for meta_path in root.rglob("experiment_metadata.json"):
        row, warning = _extract_from_run(meta_path.parent)
        if warning:
            warnings.append(warning)
        if row:
            rows.append(row)
    return deduplicate_baselines(rows), warnings


def read_god_baselines_from_csv(path: str | Path, *, warn_if_no_god: bool = True) -> tuple[list[dict[str, Any]], list[str]]:
    """Import GOD/GOD rows from current batch CSVs and legacy verification CSVs.

    The importer deliberately requires both agents to be GOD. Handedness suffixes
    (god_R/god_L, god_bfs_R/god_bfs_L) are presentation labels, not different solvers.
    """
    path = Path(path)
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    recognized = 0
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                return [], [f"GOD CSV 没有表头：{path}"]
            for line_no, source in enumerate(reader, start=2):
                name_a = _first_nonempty(source.get("agent_a_algorithm"), source.get("algorithm_a"))
                name_b = _first_nonempty(source.get("agent_b_algorithm"), source.get("algorithm_b"))
                if not (is_god_algorithm(name_a) and is_god_algorithm(name_b)):
                    continue
                recognized += 1

                status = str(_first_nonempty(source.get("status"), source.get("execution_status"), "") or "").lower()
                success = str(source.get("success") or "").strip().lower() in {"true", "1", "yes", "y", "success"}
                if not (status.startswith("success") or success):
                    warnings.append(f"CSV 第 {line_no} 行 GOD 实验未明确成功，跳过")
                    continue

                cfg_a = _json_dict(_first_nonempty(source.get("algorithm_a_config"), source.get("agent_a_algorithm_config")))
                cfg_b = _json_dict(_first_nonempty(source.get("algorithm_b_config"), source.get("agent_b_algorithm_config")))
                assumptions = _json_dict(source.get("model_assumptions"))
                opt_a = _positive_int(cfg_a.get("optimal_joint_rendezvous_steps"))
                opt_b = _positive_int(cfg_b.get("optimal_joint_rendezvous_steps"))
                if opt_a and opt_b and opt_a != opt_b:
                    warnings.append(f"CSV 第 {line_no} 行 A/B GOD 最优步数不一致，跳过")
                    continue
                actual_steps = _positive_int(source.get("steps"))
                explicit_optimal = _positive_int(_first_nonempty(
                    source.get("god_optimal_steps"), source.get("optimal_joint_rendezvous_steps"), opt_a, opt_b
                ))
                optimal = explicit_optimal or actual_steps
                if optimal is None:
                    warnings.append(f"CSV 第 {line_no} 行缺少 GOD 最优步数，未导入")
                    continue
                if explicit_optimal is not None and actual_steps is not None and actual_steps != explicit_optimal:
                    warnings.append(f"CSV 第 {line_no} 行 GOD 实际步数与显式最优步数不一致（{actual_steps}/{explicit_optimal}），跳过")
                    continue

                movement_rule = _first_nonempty(source.get("movement_rule"), assumptions.get("movement"), DEFAULT_MOVEMENT_RULE)
                rendezvous_rule = _first_nonempty(source.get("rendezvous_rule"), assumptions.get("rendezvous"), DEFAULT_RENDEZVOUS_RULE)
                route = _first_nonempty(source.get("rendezvous_pair"), cfg_a.get("rendezvous_pair"), cfg_b.get("rendezvous_pair"), "")
                if isinstance(route, str) and route.strip():
                    try:
                        route = json.loads(route)
                    except json.JSONDecodeError:
                        pass
                baseline_id = _first_nonempty(source.get("run_id"), source.get("case_name"), source.get("scenario_id"), f"{path.stem}:{line_no}")
                row = {
                    "baseline_id": str(baseline_id),
                    "map_fingerprint": str(_first_nonempty(source.get("map_fingerprint"), "") or "").strip(),
                    "map_name": _first_nonempty(source.get("map_id"), source.get("map_name"), ""),
                    "map_width": _first_nonempty(source.get("map_width"), ""),
                    "map_height": _first_nonempty(source.get("map_height"), ""),
                    "agent_a_start": _position(_first_nonempty(source.get("agent_a_start"), source.get("agent_a_start_position"))),
                    "agent_b_start": _position(_first_nonempty(source.get("agent_b_start"), source.get("agent_b_start_position"))),
                    "god_optimal_steps": optimal,
                    "rendezvous_pair": json.dumps(route, ensure_ascii=False) if isinstance(route, (list, tuple)) else (route or ""),
                    "movement_rule": movement_rule,
                    "rendezvous_rule": rendezvous_rule,
                    "model_version": _first_nonempty(source.get("model_version"), ""),
                    "source_run_id": str(_first_nonempty(source.get("run_id"), source.get("scenario_id"), source.get("case_name"), "") or ""),
                    "source_path": str(path.resolve()),
                }
                if baseline_key(row) is None:
                    warnings.append(f"CSV 第 {line_no} 行缺少地图指纹或双方初始坐标，无法安全匹配")
                    continue
                rows.append(row)
    except OSError as exc:
        warnings.append(f"无法读取 GOD 汇总 CSV：{exc}")

    if recognized == 0 and not warnings and warn_if_no_god:
        warnings.append("未识别到 GOD/GOD 实验行。支持 god、god_bfs、god_bfs_oracle 及带 _R/_L、_right/_left 后缀的名称；请确认 A、B 两个算法均为 GOD。")
    elif recognized and not rows and not warnings:
        warnings.append("检测到 GOD/GOD 行，但没有记录满足成功状态、最优步数、地图指纹和双方起点要求。")
    return deduplicate_baselines(rows), warnings


def deduplicate_baselines(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    conflicts: set[tuple[str, str, str, str, str]] = set()
    for row in rows:
        key = baseline_key(row)
        if key is None or key in conflicts:
            continue
        current = unique.get(key)
        if current is None:
            unique[key] = dict(row)
        elif int(current["god_optimal_steps"]) != int(row["god_optimal_steps"]):
            # Conflicting GOD results for identical conditions are unsafe; keep neither.
            unique.pop(key, None)
            conflicts.add(key)
    return list(unique.values())


def load_baseline_csv(path: str | Path) -> tuple[list[dict[str, Any]], list[str]]:
    path = Path(path)
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
        return deduplicate_baselines(rows), []
    except OSError as exc:
        return [], [f"无法读取基准索引：{exc}"]


def save_baseline_csv(path: str | Path, rows: list[dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def attach_god_metrics(records: list[dict[str, Any]], baselines: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    lookup = {baseline_key(row): row for row in baselines if baseline_key(row) is not None}
    matched = 0
    output = []
    for original in records:
        row = dict(original)
        key = baseline_key(row)
        baseline = lookup.get(key) if key else None
        optimal = _positive_int(baseline.get("god_optimal_steps")) if baseline else None
        row["god_optimal_steps"] = optimal
        steps = _positive_int(row.get("steps"))
        success = row.get("success_bool")
        row["optimality_gap_ratio"] = (steps / optimal) if success is True and steps and optimal else None
        row["god_baseline_id"] = baseline.get("baseline_id", "") if baseline else ""
        row["god_baseline_match"] = bool(baseline)
        if baseline:
            matched += 1
        output.append(row)
    return output, matched
