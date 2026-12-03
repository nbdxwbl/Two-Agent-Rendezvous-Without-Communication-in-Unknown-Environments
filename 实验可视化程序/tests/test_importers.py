import csv
import json
from pathlib import Path

from core.importers import looks_like_batch_csv, read_batch_csv, read_experiment_folder


def test_batch_csv_import(tmp_path):
    path = tmp_path / "batch.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["run_id", "map_name", "success", "status", "steps", "two_n_steps", "agent_a_algorithm", "agent_b_algorithm"])
        writer.writeheader()
        writer.writerow({"run_id": "r1", "map_name": "maze32", "success": "True", "status": "success_adjacent", "steps": 50, "two_n_steps": 100, "agent_a_algorithm": "dfs", "agent_b_algorithm": "bfs"})
    rows, warnings = read_batch_csv(path)
    assert len(rows) == 1
    assert rows[0]["efficiency"] == 0.5
    assert not warnings


def test_folder_scan_does_not_need_steps_jsonl(tmp_path):
    run = tmp_path / "dfs" / "maze32" / "exp" / "run_001"
    run.mkdir(parents=True)
    (run / "experiment_metadata.json").write_text(json.dumps({
        "run_id": "run_001", "status": "success_adjacent", "success": True, "steps": 60,
        "common_component_size_n": 60, "map_id": "maze32", "map_width": 32, "map_height": 32,
        "algorithm_a": "dfs", "algorithm_b": "bfs", "created_at": "2026-01-01T00:00:00Z"
    }), encoding="utf-8")
    (run / "summary.json").write_text(json.dumps({"status": "success_adjacent", "success": True, "steps": 60, "max_steps": 120, "elapsed_seconds": 0.2}), encoding="utf-8")
    (run / "config_snapshot.json").write_text(json.dumps({"map": {"category": "maze"}}), encoding="utf-8")
    rows, warnings = read_experiment_folder(tmp_path)
    assert len(rows) == 1
    assert rows[0]["efficiency"] == 0.5
    assert rows[0]["map_category"] == "maze"
    assert not warnings


def test_folder_import_reads_initial_heading_from_config_snapshot(tmp_path):
    run = tmp_path / "dfs_L__dfs_R" / "up_down" / "maze" / "run_002"
    run.mkdir(parents=True)
    (run / "experiment_metadata.json").write_text(json.dumps({
        "run_id": "run_002", "status": "success_same_cell", "success": True, "steps": 15,
        "common_component_size_n": 20, "map_id": "maze", "algorithm_a": "dfs_L", "algorithm_b": "dfs_R",
    }), encoding="utf-8")
    (run / "summary.json").write_text(json.dumps({"status": "success_same_cell", "success": True, "steps": 15}), encoding="utf-8")
    (run / "config_snapshot.json").write_text(json.dumps({
        "map": {"category": "maze"},
        "algorithms": {
            "agent_a": {"name": "dfs", "handedness": "left", "initial_heading": "up"},
            "agent_b": {"name": "dfs", "handedness": "right", "initial_heading": "down"},
        },
    }), encoding="utf-8")
    rows, warnings = read_experiment_folder(tmp_path)
    assert len(rows) == 1
    assert rows[0]["initial_mode_label"] == "up_down"
    assert rows[0]["agent_a_initial_heading"] == "up"
    assert rows[0]["agent_b_initial_heading"] == "down"
    assert not warnings


def test_legacy_verification_csv_gets_stable_run_id(tmp_path):
    path = tmp_path / "verification.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["case_name", "scenario_id", "map_name", "success", "status", "steps", "two_n_steps"])
        writer.writeheader()
        writer.writerow({"case_name":"maze_god_R_god_L_s2026", "scenario_id":"VFY_123", "map_name":"maze512-1-0.map",
                         "success":"True", "status":"success_same_cell", "steps":12, "two_n_steps":100})
    rows, warnings = read_batch_csv(path)
    assert len(rows) == 1
    assert rows[0]["run_id"] == "legacy:maze_god_R_god_L_s2026"
    assert rows[0]["success_bool"] is True
    assert not warnings


def test_batch_csv_detector_accepts_legacy_verification_and_regular_batch(tmp_path):
    legacy = tmp_path / "verification.csv"
    with legacy.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["case_name", "map_id", "agent_a_algorithm", "agent_b_algorithm", "steps", "status"])
        writer.writeheader()
    assert looks_like_batch_csv(legacy)
    ordinary = tmp_path / "batch.csv"
    with ordinary.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["run_id", "map_name", "agent_a_algorithm", "agent_b_algorithm", "steps", "success"])
        writer.writeheader()
    assert looks_like_batch_csv(ordinary)
    unrelated = tmp_path / "baseline_index.csv"
    with unrelated.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["baseline_id", "map_name", "god_optimal_steps"])
        writer.writeheader()
    assert not looks_like_batch_csv(unrelated)
