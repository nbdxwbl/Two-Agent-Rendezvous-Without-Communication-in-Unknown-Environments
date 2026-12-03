import csv
import json
from pathlib import Path

from core.god_baselines import (
    attach_god_metrics, baseline_key, deduplicate_baselines,
    read_god_baselines_from_folder, save_baseline_csv, load_baseline_csv,
)


def _metadata(run, optimal=10, actual=10, a=(1, 1), b=(8, 8), map_hash="hash-a"):
    run.mkdir(parents=True)
    meta = {
        "run_id": run.name, "algorithm_a": "god_bfs_oracle", "algorithm_b": "god_bfs_oracle",
        "map_fingerprint": map_hash, "map_id": "maze32", "map_width": 32, "map_height": 32,
        "agent_a_start": list(a), "agent_b_start": list(b), "model_version": "1.0",
        "algorithm_a_config": {"optimal_joint_rendezvous_steps": optimal, "rendezvous_pair": [[4, 4], [4, 5]]},
        "algorithm_b_config": {"optimal_joint_rendezvous_steps": optimal},
        "model_assumptions": {"movement": "four-neighbor", "rendezvous": "same cell or Manhattan distance one"},
    }
    (run / "experiment_metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    (run / "summary.json").write_text(json.dumps({"steps": actual, "status": "success_adjacent", "success": True}), encoding="utf-8")


def test_import_god_folder_and_match(tmp_path):
    run = tmp_path / "run_001"
    _metadata(run, 10, 10)
    rows, warnings = read_god_baselines_from_folder(tmp_path)
    assert not warnings
    assert len(rows) == 1
    assert rows[0]["god_optimal_steps"] == 10
    ordinary = [{"map_fingerprint": "hash-a", "agent_a_start": [1, 1], "agent_b_start": [8, 8], "steps": 15, "success_bool": True}]
    attached, matched = attach_god_metrics(ordinary, rows)
    assert matched == 1
    assert attached[0]["optimality_gap_ratio"] == 1.5


def test_different_start_does_not_match(tmp_path):
    run = tmp_path / "run_001"
    _metadata(run)
    rows, _ = read_god_baselines_from_folder(tmp_path)
    attached, matched = attach_god_metrics([{"map_fingerprint":"hash-a", "agent_a_start":[2,2], "agent_b_start":[8,8], "steps":15, "success_bool":True}], rows)
    assert matched == 0
    assert attached[0]["optimality_gap_ratio"] is None


def test_different_map_hash_does_not_match(tmp_path):
    run = tmp_path / "run_001"
    _metadata(run)
    rows, _ = read_god_baselines_from_folder(tmp_path)
    attached, matched = attach_god_metrics([{"map_fingerprint":"hash-b", "agent_a_start":[1,1], "agent_b_start":[8,8], "steps":15, "success_bool":True}], rows)
    assert matched == 0


def test_conflicting_baselines_excluded():
    base = {"map_fingerprint":"h", "agent_a_start":[1,1], "agent_b_start":[2,2], "god_optimal_steps":3}
    conflict = dict(base, god_optimal_steps=4)
    third = dict(base, god_optimal_steps=3)
    assert deduplicate_baselines([base, conflict, third]) == []


def test_baseline_index_roundtrip(tmp_path):
    row = {"baseline_id":"r1", "map_fingerprint":"h", "agent_a_start":"[1,1]", "agent_b_start":"[2,2]", "god_optimal_steps":3}
    path = tmp_path / "index.csv"
    save_baseline_csv(path, [row])
    loaded, warnings = load_baseline_csv(path)
    assert not warnings
    assert len(loaded) == 1
    assert loaded[0]["god_optimal_steps"] == "3"


def test_failed_god_run_is_not_imported(tmp_path):
    run = tmp_path / "run_failed"
    _metadata(run, 10, 10)
    (run / "summary.json").write_text(json.dumps({"steps": 10, "status": "max_steps_reached", "success": False}), encoding="utf-8")
    rows, warnings = read_god_baselines_from_folder(tmp_path)
    assert rows == []
    assert any("未明确成功" in warning for warning in warnings)


def test_model_assumptions_are_used_for_matching():
    baseline = {"map_fingerprint":"h", "agent_a_start":[1,1], "agent_b_start":[2,2], "god_optimal_steps":4,
                "movement_rule":"four-neighbor", "rendezvous_rule":"same cell or Manhattan distance one"}
    ordinary = {"map_fingerprint":"h", "agent_a_start":[1,1], "agent_b_start":[2,2], "steps":8, "success_bool":True,
                "model_assumptions":{"movement":"four-neighbor", "rendezvous":"same cell or Manhattan distance one"}}
    attached, matched = attach_god_metrics([ordinary], [baseline])
    assert matched == 1
    assert attached[0]["optimality_gap_ratio"] == 2.0


def test_import_handedness_suffixed_god_batch_csv(tmp_path):
    path = tmp_path / "god_batch.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "run_id", "map_fingerprint", "map_name", "map_width", "map_height",
            "agent_a_start", "agent_b_start", "agent_a_algorithm", "agent_b_algorithm",
            "steps", "status", "success", "movement_rule", "rendezvous_rule",
        ])
        writer.writeheader()
        writer.writerow({
            "run_id": "god-run-1", "map_fingerprint": "sha-map-1", "map_name": "maze512-1-0",
            "map_width": 512, "map_height": 512, "agent_a_start": "[10, 20]", "agent_b_start": "[400, 300]",
            "agent_a_algorithm": "god_R", "agent_b_algorithm": "god_L", "steps": 3152,
            "status": "success_same_cell", "success": "True", "movement_rule": "four-neighbor",
            "rendezvous_rule": "same cell or Manhattan distance one",
        })
    rows, warnings = __import__("core.god_baselines", fromlist=["read_god_baselines_from_csv"]).read_god_baselines_from_csv(path)
    assert len(rows) == 1
    assert rows[0]["god_optimal_steps"] == 3152
    assert rows[0]["agent_a_start"] == "[10,20]"
    assert rows[0]["rendezvous_rule"] == "same cell or Manhattan distance one"
    assert not warnings


def test_god_algorithm_aliases_accept_direction_suffixes():
    from core.god_baselines import is_god_algorithm
    assert is_god_algorithm("god_R")
    assert is_god_algorithm("god_L")
    assert is_god_algorithm("god_bfs_oracle_right")
    assert is_god_algorithm("god_bfs (left)")
    assert not is_god_algorithm("dfs_R")


def test_rendezvous_rules_with_clear_diagonal_do_not_collapse_to_manhattan_one():
    manhattan = {"map_fingerprint":"h", "agent_a_start":[1,1], "agent_b_start":[2,2],
                 "god_optimal_steps":4, "rendezvous_rule":"same cell or Manhattan distance one"}
    diagonal = dict(manhattan, rendezvous_rule="same cell, orthogonal neighbor, or clear diagonal (both side cells traversable)")
    assert baseline_key(manhattan) != baseline_key(diagonal)


def test_csv_import_preserves_json_model_assumptions(tmp_path):
    path = tmp_path / "god_assumptions.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "map_fingerprint", "agent_a_start", "agent_b_start", "agent_a_algorithm", "agent_b_algorithm",
            "steps", "status", "success", "model_assumptions",
        ])
        writer.writeheader()
        writer.writerow({
            "map_fingerprint":"hash", "agent_a_start":"[1,2]", "agent_b_start":"[7,8]",
            "agent_a_algorithm":"god_bfs_oracle_R", "agent_b_algorithm":"god_bfs_oracle_L",
            "steps":12, "status":"success_adjacent", "success":"true",
            "model_assumptions":json.dumps({"movement":"four-neighbor", "rendezvous":"same cell or Manhattan distance one"}),
        })
    from core.god_baselines import read_god_baselines_from_csv
    rows, warnings = read_god_baselines_from_csv(path)
    assert len(rows) == 1
    assert baseline_key(rows[0])[-1] == "same-cell-or-manhattan-1"
    assert not warnings


def test_god_csv_can_be_used_as_its_own_ogr_baseline(tmp_path):
    from core.god_baselines import read_god_baselines_from_csv
    from core.importers import read_batch_csv
    path = tmp_path / "god_batch.csv"
    fields = ["run_id", "map_fingerprint", "map_name", "map_width", "map_height", "agent_a_start", "agent_b_start",
              "agent_a_algorithm", "agent_b_algorithm", "steps", "status", "success", "two_n_steps"]
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader()
        writer.writerow({"run_id":"g1", "map_fingerprint":"map-hash", "map_name":"maze512-1-0",
                         "map_width":512, "map_height":512, "agent_a_start":"[1,2]", "agent_b_start":"[10,20]",
                         "agent_a_algorithm":"god_R", "agent_b_algorithm":"god_L", "steps":30,
                         "status":"success_same_cell", "success":"True", "two_n_steps":100})
    baselines, baseline_warnings = read_god_baselines_from_csv(path)
    records, record_warnings = read_batch_csv(path)
    attached, matched = attach_god_metrics(records, baselines)
    assert len(baselines) == 1 and len(records) == 1
    assert matched == 1
    assert attached[0]["optimality_gap_ratio"] == 1.0
    assert not baseline_warnings and not record_warnings


def test_folder_import_accepts_god_handedness_names(tmp_path):
    run = tmp_path / "run_god_lr"
    _metadata(run)
    meta_path = run / "experiment_metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["algorithm_a"] = "god_R"
    meta["algorithm_b"] = "god_L"
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    rows, warnings = read_god_baselines_from_folder(tmp_path)
    assert len(rows) == 1
    assert not warnings
