import csv
import json
from pathlib import Path
from .analysis_engine import normalize_record


def _json(path):
    try:
        value=json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value,dict) else {}
    except (OSError,json.JSONDecodeError): return {}



def looks_like_batch_csv(path):
    """Return True for regular batch or legacy verification summary CSVs."""
    path = Path(path)
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            header = next(reader, None)
        if not header:
            return False
        fields = {str(value).strip() for value in header}
        has_map = bool(fields & {"map_name", "map_id"})
        has_a = bool(fields & {"agent_a_algorithm", "algorithm_a"})
        has_b = bool(fields & {"agent_b_algorithm", "algorithm_b"})
        has_steps = "steps" in fields
        has_outcome = bool(fields & {"status", "success", "execution_status"})
        return has_map and has_a and has_b and has_steps and has_outcome
    except OSError:
        return False


def read_batch_csv(path):
    path=Path(path); rows=[]; warnings=[]
    try:
        with path.open("r",newline="",encoding="utf-8-sig") as f:
            reader=csv.DictReader(f)
            if not reader.fieldnames: return [],[f"CSV has no header: {path}"]
            for i,row in enumerate(reader,start=2):
                row["source_type"]="batch_csv"; row["source_file"]=str(path)
                if not row.get("run_id"):
                    # Legacy lightweight-verification CSVs used case_name/scenario_id
                    # instead of the regular batch run_id column.
                    legacy_identity = row.get("case_name") or row.get("scenario_id")
                    if legacy_identity:
                        row["run_id"] = f"legacy:{legacy_identity}"
                if not row.get("run_id") and not row.get("map_name"):
                    warnings.append(f"Skipped empty row {i}: {path.name}"); continue
                rows.append(normalize_record(row))
    except OSError as exc: warnings.append(f"Cannot read CSV {path}: {exc}")
    return rows,warnings


def read_experiment_folder(root):
    root=Path(root).expanduser().resolve(); rows=[]; warnings=[]
    if not root.is_dir(): return [],[f"Experiment directory does not exist: {root}"]
    candidates=[]; seen=set(); index_path=root/"experiment_index.json"
    if index_path.is_file():
        index=_json(index_path)
        for item in index.get("experiments",[]) if isinstance(index.get("experiments"),list) else []:
            rel=str(item.get("relative_path") or "")
            if not rel: continue
            candidate=(root/rel).resolve()
            try: candidate.relative_to(root)
            except ValueError:
                warnings.append(f"Ignored unsafe index path: {rel}"); continue
            if candidate not in seen: seen.add(candidate); candidates.append(candidate)
    # Reconcile stale index by finding runs not yet indexed. Only compact metadata files are read.
    for meta_path in root.rglob("experiment_metadata.json"):
        candidate=meta_path.parent.resolve()
        if candidate not in seen: seen.add(candidate); candidates.append(candidate)
    for run_dir in candidates:
        meta_path=run_dir/"experiment_metadata.json"; summary_path=run_dir/"summary.json"
        if not meta_path.is_file(): continue
        metadata=_json(meta_path)
        if not metadata:
            warnings.append(f"Unreadable metadata: {meta_path}"); continue
        summary=_json(summary_path) if summary_path.is_file() else {}
        config=_json(run_dir/"config_snapshot.json")
        scenario=metadata.get("scenario") if isinstance(metadata.get("scenario"),dict) else {}
        map_cfg=config.get("map") if isinstance(config.get("map"),dict) else {}
        algorithms_cfg=config.get("algorithms") if isinstance(config.get("algorithms"),dict) else {}
        algo_a_cfg=metadata.get("algorithm_a_config") if isinstance(metadata.get("algorithm_a_config"),dict) else algorithms_cfg.get("agent_a", {})
        algo_b_cfg=metadata.get("algorithm_b_config") if isinstance(metadata.get("algorithm_b_config"),dict) else algorithms_cfg.get("agent_b", {})
        if not isinstance(algo_a_cfg, dict): algo_a_cfg = {}
        if not isinstance(algo_b_cfg, dict): algo_b_cfg = {}
        row={**metadata,"source_type":"experiment_folder","source_file":str(run_dir),"run_directory":str(run_dir),
             "status":summary.get("status",metadata.get("status","unknown")),"success":summary.get("success",metadata.get("success")),
             "steps":summary.get("steps",metadata.get("steps")),"max_steps":summary.get("max_steps",metadata.get("max_steps")),
             "elapsed_seconds":summary.get("elapsed_seconds",metadata.get("elapsed_seconds")),
             "started_at":summary.get("started_at",metadata.get("created_at")),"finished_at":summary.get("finished_at",metadata.get("finished_at")),
             "final_distance":summary.get("final_distance",metadata.get("final_distance")),"common_component_size_n":metadata.get("common_component_size_n"),
             "start_seed":scenario.get("start_seed",metadata.get("start_seed","")),"algorithm_seed":metadata.get("algorithm_seed",""),
             "map_name":metadata.get("map_name",metadata.get("map_id","unknown_map")),"map_category":map_cfg.get("category",""),
             "agent_a_algorithm":metadata.get("algorithm_a",""),"agent_b_algorithm":metadata.get("algorithm_b",""),
             "agent_a_heading":metadata.get("agent_a_heading", algo_a_cfg.get("initial_heading", "")),
             "agent_b_heading":metadata.get("agent_b_heading", algo_b_cfg.get("initial_heading", "")),
             "algorithm_a_config":algo_a_cfg,"algorithm_b_config":algo_b_cfg,
             "map_effective_blocked_ratio":(1-float(metadata["map_free_cells"])/(float(metadata["map_width"])*float(metadata["map_height"])))
                 if metadata.get("map_free_cells") is not None and metadata.get("map_width") and metadata.get("map_height") else None}
        rows.append(normalize_record(row))
    if not rows: warnings.append(f"No experiment_metadata.json records found under: {root}")
    return rows,warnings
