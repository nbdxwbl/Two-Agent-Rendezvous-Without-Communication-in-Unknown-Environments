from collections import defaultdict
import json
from math import sqrt
from statistics import mean, median, stdev


def as_bool(value):
    if isinstance(value, bool): return value
    if value is None or value == "": return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y", "success"}: return True
    if text in {"false", "0", "no", "n", "failed", "failure"}: return False
    return None


def as_float(value):
    if value is None or value == "": return None
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else None
    except (TypeError, ValueError): return None


def wilson_interval(successes, total, z=1.96):
    if total <= 0: return None, None
    p = successes / total
    d = 1 + z*z/total
    c = (p + z*z/(2*total))/d
    m = z*sqrt(p*(1-p)/total + z*z/(4*total*total))/d
    return max(0.0, c-m), min(1.0, c+m)



def normalize_heading(value):
    """Normalize supported initial headings without guessing missing values."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    aliases = {
        "up": "up", "north": "up", "n": "up", "上": "up", "北": "up", "向上": "up",
        "right": "right", "east": "right", "e": "right", "右": "right", "东": "right", "向右": "right",
        "down": "down", "south": "down", "s": "down", "下": "down", "南": "down", "向下": "down",
        "left": "left", "west": "left", "w": "left", "左": "left", "西": "left", "向左": "left",
    }
    return aliases.get(text)


def _config_dict(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _first_nonempty(*values):
    for value in values:
        if value not in (None, ""):
            return value
    return None


def _parameter_summary(config):
    """Compact, human-readable algorithm configuration for the detail table."""
    config = _config_dict(config)
    parts = []
    handedness = config.get("handedness")
    if handedness in {"left", "right"}:
        parts.append("左优先" if handedness == "left" else "右优先")
    heading = normalize_heading(config.get("initial_heading"))
    if heading:
        parts.append({"up": "朝上", "right": "朝右", "down": "朝下", "left": "朝左"}[heading])
    branch = str(config.get("branch_order") or "").lower()
    branch_labels = {
        "left_forward_right": "L→F→R", "right_forward_left": "R→F→L",
        "left_forward_right_back": "L→F→R→B", "right_forward_left_back": "R→F→L→B",
    }
    if branch:
        parts.append("分支 " + branch_labels.get(branch, branch))
    wall = config.get("wall_following")
    if wall:
        parts.append({"left_hand": "左手贴墙", "right_hand": "右手贴墙"}.get(str(wall), str(wall)))
    action = config.get("action")
    if action:
        parts.append("动作 " + str(action))
    return " / ".join(parts) if parts else "—"


def normalize_record(record):
    row = dict(record)
    success = as_bool(row.get("success"))
    status = str(row.get("status") or "").strip()
    if success is None and status:
        normalized_status = status.lower()
        if normalized_status.startswith("success"):
            success = True
        elif normalized_status in {"max_steps_reached", "failed", "failure", "unreachable", "no_path", "collision_failure"}:
            success = False
    row["success_bool"] = success
    row["status"] = status or ("success" if success else "unknown")
    scenario = _config_dict(row.get("scenario"))
    conditions = _config_dict(row.get("experiment_conditions"))
    max_steps = as_float(_first_nonempty(row.get("max_steps"), conditions.get("max_steps")))
    n = as_float(_first_nonempty(row.get("common_component_size_n"), conditions.get("common_component_size_n"), scenario.get("common_component_size_n")))
    step_rule = str(_first_nonempty(row.get("step_limit_rule"), conditions.get("step_limit_rule"), "") or "").strip().lower()
    if n is None and max_steps is not None and step_rule in {"2n", "2*n", "2_n"}:
        n = max_steps / 2
    two_n = as_float(row.get("two_n_steps"))
    if two_n is None and n is not None and n > 0: two_n = 2*n
    steps = as_float(row.get("steps"))
    row.update(common_component_size_n=n, two_n_steps=two_n, steps=steps, max_steps=max_steps)
    if success is True and steps is not None and two_n is not None and two_n > 0:
        ratio = as_float(row.get("steps_over_2n"))
        row["efficiency"] = ratio if ratio is not None else steps/two_n
    else: row["efficiency"] = None
    for field in ("elapsed_seconds", "initial_distance", "final_distance", "map_width", "map_height", "map_free_cells", "map_effective_blocked_ratio"):
        row[field] = as_float(_first_nonempty(row.get(field), scenario.get(field), conditions.get(field)))
    width_value, height_value = row.get("map_width"), row.get("map_height")
    row["map_size_sort"] = (width_value * 1_000_000 + height_value) if width_value is not None and height_value is not None else None
    row["map_name"] = str(row.get("map_name") or row.get("map_id") or "unknown_map")
    category = str(row.get("map_category") or row.get("category") or "").strip()
    if not category:
        low = row["map_name"].lower()
        category = next((v for v in ("maze", "random", "rooms", "room") if v in low), "other")
        if category == "room": category = "rooms"
    row["map_category"] = category or "other"
    a = str(row.get("agent_a_algorithm") or row.get("algorithm_a") or "unknown")
    b = str(row.get("agent_b_algorithm") or row.get("algorithm_b") or "unknown")
    ah, bh = str(row.get("agent_a_handedness") or ""), str(row.get("agent_b_handedness") or "")
    cfg_a = _config_dict(row.get("algorithm_a_config"))
    cfg_b = _config_dict(row.get("algorithm_b_config"))
    if not ah: ah = str(cfg_a.get("handedness") or "")
    if not bh: bh = str(cfg_b.get("handedness") or "")

    # In this project's run metadata and batch CSV, agent_a_heading /
    # agent_b_heading are the configured initial headings (not final headings).
    heading_a = normalize_heading(_first_nonempty(
        row.get("agent_a_initial_heading"), row.get("agent_a_heading"),
        row.get("initial_heading_a"), cfg_a.get("initial_heading"),
    ))
    heading_b = normalize_heading(_first_nonempty(
        row.get("agent_b_initial_heading"), row.get("agent_b_heading"),
        row.get("initial_heading_b"), cfg_b.get("initial_heading"),
    ))
    # Older metadata may only retain the pair directory label, e.g. up_down.
    pair_hint = str(_first_nonempty(row.get("heading_pair"), row.get("initial_mode_key"), "") or "").strip().lower()
    if (heading_a is None or heading_b is None) and "_" in pair_hint:
        pair_parts = pair_hint.split("_", 1)
        if len(pair_parts) == 2:
            heading_a = heading_a or normalize_heading(pair_parts[0])
            heading_b = heading_b or normalize_heading(pair_parts[1])

    row["agent_a_initial_heading"] = heading_a or ""
    row["agent_b_initial_heading"] = heading_b or ""
    row["initial_mode_key"] = f"{heading_a or 'unknown'}_{heading_b or 'unknown'}"
    row["algorithm_parameters_label"] = (
        f"A[{_parameter_summary(cfg_a)}]  B[{_parameter_summary(cfg_b)}]"
        + (f"  ·  规则 {step_rule}" if step_rule else "")
    )
    start_seed = _first_nonempty(row.get("start_seed"), scenario.get("start_seed"), conditions.get("start_seed"))
    row["start_seed"] = start_seed if start_seed is not None else ""
    row["start_seed_sort"] = as_float(start_seed)
    seed_a = _first_nonempty(row.get("agent_a_algorithm_seed"), conditions.get("agent_a_algorithm_seed"), row.get("algorithm_seed"), conditions.get("algorithm_seed"))
    seed_b = _first_nonempty(row.get("agent_b_algorithm_seed"), conditions.get("agent_b_algorithm_seed"), row.get("algorithm_seed"), conditions.get("algorithm_seed"))
    row["algorithm_seed_label"] = f"A:{seed_a if seed_a is not None else '—'} / B:{seed_b if seed_b is not None else '—'}"
    row["algorithm_seed_sort"] = as_float(seed_a if seed_a is not None else seed_b)
    if heading_a and heading_b:
        row["initial_mode_label"] = row["initial_mode_key"]
    elif heading_a or heading_b:
        row["initial_mode_label"] = f"{heading_a or '未知'}_{heading_b or '未知'}"
    else:
        row["initial_mode_label"] = "未知初始方式"
    row["initial_mode_complete"] = bool(heading_a and heading_b)

    # Keep a stable base label so repeated normalization never appends the
    # same handedness suffix more than once. Some source metadata already
    # includes "(left)" / "(right)" in the algorithm name.
    def _algorithm_display(agent, raw_name, handedness):
        base_key = f"{agent}_algorithm_base"
        base = str(row.get(base_key) or raw_name or "unknown").strip()
        if handedness:
            suffix = f" ({handedness})"
            while base.lower().endswith(suffix.lower()):
                base = base[:-len(suffix)].rstrip()
            row[base_key] = base
            lower = base.lower().rstrip()
            encoded_side = None
            if lower.endswith(("_r", "-r", "_right", "-right", " right")):
                encoded_side = "right"
            elif lower.endswith(("_l", "-l", "_left", "-left", " left")):
                encoded_side = "left"
            # Algorithm IDs such as dfs_R / explore_corner_L already carry
            # their handedness, so adding another parenthetical label is noise.
            return base if encoded_side == handedness.lower() else base + suffix
        row[base_key] = base
        return base

    row["agent_a_algorithm"] = _algorithm_display("agent_a", a, ah)
    row["agent_b_algorithm"] = _algorithm_display("agent_b", b, bh)
    row["algorithm_pair_label"] = f"{row['agent_a_algorithm']} / {row['agent_b_algorithm']}"
    row["run_id"] = str(row.get("run_id") or "")
    row["run_directory"] = str(row.get("run_directory") or row.get("relative_path") or "")
    row["source_type"] = str(row.get("source_type") or "unknown")
    return row


def deduplicate_records(records):
    by_id, anonymous = {}, []
    for raw in records:
        row = normalize_record(raw)
        rid = row.get("run_id")
        if not rid:
            anonymous.append(row)
        elif rid not in by_id:
            by_id[rid] = row
        elif by_id[rid].get("source_type") != "experiment_folder" and row.get("source_type") == "experiment_folder":
            merged = dict(by_id[rid]); merged.update({k:v for k,v in row.items() if v not in (None, "")}); by_id[rid] = merged
        else:
            for k,v in row.items():
                if by_id[rid].get(k) in (None, "") and v not in (None, ""): by_id[rid][k] = v
    result = list(by_id.values()) + anonymous
    result.sort(key=lambda r: (str(r.get("map_category")), str(r.get("map_name")), str(r.get("algorithm_pair_label")), str(r.get("run_id"))))
    return result, len(records)-len(result)


def summarize(records):
    rows = [normalize_record(r) for r in records]
    valid = [r for r in rows if r["success_bool"] is not None]
    successes = [r for r in valid if r["success_bool"] is True]
    failures = [r for r in valid if r["success_bool"] is False]
    eff = [r["efficiency"] for r in successes if r.get("efficiency") is not None]
    steps = [r["steps"] for r in successes if r.get("steps") is not None]
    times = [r["elapsed_seconds"] for r in rows if r.get("elapsed_seconds") is not None]
    low, high = wilson_interval(len(successes), len(valid))
    return {"total":len(rows), "valid":len(valid), "successes":len(successes), "failures":len(failures), "unknown":len(rows)-len(valid),
            "success_rate":len(successes)/len(valid) if valid else None, "success_ci_low":low, "success_ci_high":high,
            "mean_efficiency":mean(eff) if eff else None, "median_efficiency":median(eff) if eff else None,
            "std_efficiency":stdev(eff) if len(eff)>1 else (0.0 if eff else None), "min_efficiency":min(eff) if eff else None,
            "max_efficiency":max(eff) if eff else None, "mean_success_steps":mean(steps) if steps else None,
            "mean_runtime":mean(times) if times else None, "efficiency_n":len(eff)}


def group_summary(records, key):
    groups = defaultdict(list)
    for row in records: groups[str(row.get(key) or "unknown")].append(row)
    return [{"group":name, **summarize(items)} for name,items in sorted(groups.items())]


def map_summary(records):
    groups = defaultdict(list)
    for row in records: groups[str(row.get("map_name") or "unknown_map")].append(row)
    out=[]
    for name,items in sorted(groups.items()):
        first=items[0]; s=summarize(items)
        out.append({"map_name":name,"category":first.get("map_category"),"width":first.get("map_width"),"height":first.get("map_height"),
                    "runs":s["total"],"successes":s["successes"],"failures":s["failures"],"success_rate":s["success_rate"],
                    "mean_efficiency":s["mean_efficiency"],"median_efficiency":s["median_efficiency"],"std_efficiency":s["std_efficiency"],
                    "min_efficiency":s["min_efficiency"],"max_efficiency":s["max_efficiency"],"efficiency_n":s["efficiency_n"],"mean_success_steps":s["mean_success_steps"]})
    return out
