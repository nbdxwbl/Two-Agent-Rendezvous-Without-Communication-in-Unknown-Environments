import csv
import json
from pathlib import Path

from experiments.run_manager import SimulationRunManager
from tools.deduplicate_results import apply_plan, build_plan, main


def _make_run(
    root: Path,
    *,
    seed=42,
    conditions_extra=None,
    step_payload='{"step":0}\n{"step":1}\n',
    status="success_adjacent",
    elapsed=0.1,
):
    manager = SimulationRunManager(root)
    conditions = {
        "model_version": "test-model-v1",
        "map_fingerprint": "map-sha256-abc",
        "map_width": 5,
        "map_height": 3,
        "agent_a_start": [1, 1],
        "agent_b_start": [3, 1],
        "algorithm_a": "dfs",
        "algorithm_b": "dfs",
        "algorithm_seed": seed,
        "agent_a_algorithm_seed": seed,
        "agent_b_algorithm_seed": None if seed is None else seed + 1,
        "algorithm_a_config": {"handedness": "left", "version": "1.0"},
        "algorithm_b_config": {"handedness": "right", "version": "1.0"},
        "max_steps": 10,
    }
    if conditions_extra:
        conditions.update(conditions_extra)
    metadata = {
        "experiment_name": "dedup-test",
        "map_source": "generated",
        "map_id": "map-test",
        "algorithm_a": "dfs",
        "algorithm_b": "dfs",
        "algorithm_seed": seed,
        "agent_a_algorithm_seed": seed,
        "agent_b_algorithm_seed": None if seed is None else seed + 1,
        "max_steps": 10,
        "experiment_conditions": conditions,
    }
    run_dir = manager.create_run(metadata)
    (run_dir / "map_snapshot.map").write_text("map-data\n", encoding="utf-8")
    (run_dir / "steps.jsonl").write_text(step_payload, encoding="utf-8")
    (run_dir / "trajectory.csv").write_text("step,x,y\n0,1,1\n", encoding="utf-8")
    summary = {
        "status": status,
        "success": status.startswith("success"),
        "steps": 1,
        "max_steps": 10,
        "initial_distance": 2,
        "final_distance": 1,
        "map_width": 5,
        "map_height": 3,
        "map_free_cells": 15,
        "elapsed_seconds": elapsed,
        "started_at": "2026-01-01T00:00:00+00:00",
        "finished_at": f"2026-01-01T00:00:0{int(elapsed * 10)}+00:00",
        "agent_a": {"move_count": 1, "wait_count": 0, "unique_visited_cells": 2},
        "agent_b": {"move_count": 0, "wait_count": 0, "unique_visited_cells": 1},
    }
    (run_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    manager.finalize_run(run_dir, summary)
    return run_dir


def test_preview_finds_exact_duplicate_runs_without_mutating_files(tmp_path):
    root = tmp_path / "results" / "experiments"
    first = _make_run(root, elapsed=0.1)
    second = _make_run(root, elapsed=0.8)

    manager = SimulationRunManager(root)
    payload = json.loads(manager.index_json_path.read_text(encoding="utf-8"))
    plan = build_plan(root, payload["experiments"])

    assert len(plan.duplicates) == 1
    assert plan.duplicates[0][0].directory == second
    assert first.is_dir()
    assert second.is_dir()
    assert len(payload["experiments"]) == 2


def test_apply_deletes_duplicate_and_updates_json_and_csv_indexes(tmp_path):
    root = tmp_path / "results" / "experiments"
    first = _make_run(root, elapsed=0.1)
    second = _make_run(root, elapsed=0.8)
    manager = SimulationRunManager(root)
    records = json.loads(manager.index_json_path.read_text(encoding="utf-8"))["experiments"]
    plan = build_plan(root, records)

    deleted, stale = apply_plan(root, manager, plan)

    assert deleted == 1
    assert stale == 0
    assert first.is_dir()
    assert not second.exists()
    payload = json.loads(manager.index_json_path.read_text(encoding="utf-8"))
    assert payload["experiment_count"] == 1
    with manager.index_csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["run_id"] == payload["experiments"][0]["run_id"]


def test_same_conditions_but_different_trajectory_are_kept_as_conflict(tmp_path):
    root = tmp_path / "results"
    _make_run(root, step_payload='{"step":0}\n{"step":1}\n')
    _make_run(root, step_payload='{"step":0}\n{"step":2}\n')
    manager = SimulationRunManager(root)
    records = json.loads(manager.index_json_path.read_text(encoding="utf-8"))["experiments"]

    plan = build_plan(root, records)

    assert plan.duplicates == []
    assert plan.conflict_count == 1
    assert all((root / record["relative_path"]).is_dir() for record in records)


def test_unseeded_runs_are_not_automatically_deduplicated(tmp_path):
    root = tmp_path / "results"
    _make_run(root, seed=None)
    _make_run(root, seed=None)
    manager = SimulationRunManager(root)
    records = json.loads(manager.index_json_path.read_text(encoding="utf-8"))["experiments"]

    plan = build_plan(root, records)

    assert plan.duplicates == []
    assert plan.skipped_count == 2


def test_different_conditions_are_not_grouped(tmp_path):
    root = tmp_path / "results"
    _make_run(root, conditions_extra={"max_steps": 11})
    _make_run(root, conditions_extra={"max_steps": 12})
    manager = SimulationRunManager(root)
    records = json.loads(manager.index_json_path.read_text(encoding="utf-8"))["experiments"]

    plan = build_plan(root, records)

    assert plan.duplicates == []
    assert plan.conflict_count == 0


def test_incomplete_runs_are_skipped(tmp_path):
    root = tmp_path / "results"
    _make_run(root, status="timeout")
    interrupted = _make_run(root, status="interrupted")
    manager = SimulationRunManager(root)
    records = json.loads(manager.index_json_path.read_text(encoding="utf-8"))["experiments"]

    plan = build_plan(root, records)

    assert plan.duplicates == []
    assert interrupted.is_dir()
    assert plan.skipped_count >= 1


def test_verify_rebuilds_index_after_manual_folder_removal(tmp_path):
    root = tmp_path / "results"
    first = _make_run(root)
    second = _make_run(root, conditions_extra={"max_steps": 12})
    import shutil
    shutil.rmtree(second)
    manager = SimulationRunManager(root)

    manager.rebuild_index()

    payload = json.loads(manager.index_json_path.read_text(encoding="utf-8"))
    assert payload["experiment_count"] == 1
    assert payload["experiments"][0]["run_id"]
    assert first.is_dir()


def test_path_traversal_index_entry_is_never_deleted(tmp_path):
    root = tmp_path / "results"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "experiment_metadata.json").write_text("{}", encoding="utf-8")
    manager = SimulationRunManager(root)
    safe_dir = root / "safe-run"
    safe_dir.mkdir()
    records = [
        {
            "run_id": "unsafe",
            "relative_path": "../outside",
            "condition_fingerprint": "abc",
            "status": "success_adjacent",
        },
        {
            "run_id": "safe-but-incomplete",
            "relative_path": "safe-run",
            "condition_fingerprint": "abc",
            "status": "success_adjacent",
        },
    ]

    plan = build_plan(root, records)

    assert outside.is_dir()
    assert plan.duplicates == []
    assert "unsafe" not in plan.stale_run_ids
    assert plan.skipped_count == 2


def test_preview_does_not_create_a_report_by_default(tmp_path):
    root = tmp_path / "results"
    _make_run(root)
    _make_run(root)

    exit_code = main(["--root", str(root)])

    assert exit_code == 0
    assert not list(root.glob("deduplication_report*.csv"))


def test_apply_writes_one_rolling_report_and_does_not_create_more_when_clean(tmp_path):
    root = tmp_path / "results"
    _make_run(root)
    _make_run(root)

    assert main(["--root", str(root), "--apply", "--yes"]) == 0
    report = root / "deduplication_report.csv"
    assert report.is_file()
    assert not list(root.glob("deduplication_report_*.csv"))

    # No duplicates remain: a second maintenance pass must not create another report.
    assert main(["--root", str(root), "--apply", "--yes"]) == 0
    assert sorted(path.name for path in root.glob("deduplication_report*.csv")) == [
        "deduplication_report.csv"
    ]


def test_preview_report_is_created_only_when_explicitly_requested(tmp_path):
    root = tmp_path / "results"
    _make_run(root)
    _make_run(root)
    custom_report = tmp_path / "preview.csv"

    assert main(["--root", str(root), "--report", str(custom_report)]) == 0
    assert custom_report.is_file()
    assert not list(root.glob("deduplication_report*.csv"))
