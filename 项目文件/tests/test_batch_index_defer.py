from __future__ import annotations

import json
from pathlib import Path

from experiments.run_manager import SimulationRunManager


def _metadata(name: str) -> dict:
    return {
        "experiment_name": name,
        "map_id": "map-a",
        "algorithm_a": "dfs",
        "algorithm_b": "bfs",
        "algorithm_a_config": {"handedness": "left", "initial_heading": "up"},
        "algorithm_b_config": {"handedness": "right", "initial_heading": "down"},
    }


def _summary() -> dict:
    return {
        "status": "success_adjacent",
        "success": True,
        "steps": 7,
        "steps_written": 8,
        "max_steps": 100,
        "initial_distance": 8,
        "final_distance": 1,
        "elapsed_seconds": 0.25,
        "agent_a": {"move_count": 4, "wait_count": 3, "blocked_action_count": 0,
                    "unique_visited_cells": 4, "visited_cell_ratio": 0.4},
        "agent_b": {"move_count": 3, "wait_count": 4, "blocked_action_count": 0,
                    "unique_visited_cells": 3, "visited_cell_ratio": 0.3},
    }


def test_deferred_index_updates_rebuild_once_from_per_run_metadata(tmp_path, monkeypatch):
    root = tmp_path / "results"
    batch_manager = SimulationRunManager(root)
    run_manager = SimulationRunManager(root)  # Separate instance, as in run_batch.
    writes = []
    original = batch_manager._write_index_locked

    def counted(records):
        writes.append(len(records))
        return original(records)

    monkeypatch.setattr(batch_manager, "_write_index_locked", counted)

    with batch_manager.defer_index_updates():
        run_dir = run_manager.create_run(_metadata("batch-run"))
        run_manager.finalize_run(run_dir, _summary())
        assert batch_manager.index_batch_pending_path.is_file()
        assert not batch_manager.index_json_path.exists()
        assert json.loads((run_dir / "experiment_metadata.json").read_text(encoding="utf-8"))["status"] == "success_adjacent"

    assert writes == [1]
    assert not batch_manager.index_batch_pending_path.exists()
    found = batch_manager.find_experiments(experiment_name="batch-run")
    assert len(found) == 1
    assert found[0]["status"] == "success_adjacent"


def test_deferred_index_context_finalizes_index_even_when_batch_raises(tmp_path):
    manager = SimulationRunManager(tmp_path / "results")
    try:
        with manager.defer_index_updates():
            other = SimulationRunManager(manager.root_directory)
            run_dir = other.create_run(_metadata("interrupted-case"))
            other.finalize_run(run_dir, _summary())
            raise RuntimeError("simulated batch interruption")
    except RuntimeError:
        pass

    assert not manager.index_batch_pending_path.exists()
    assert len(manager.find_experiments(experiment_name="interrupted-case")) == 1


def test_stale_batch_marker_is_recovered_by_search(tmp_path):
    manager = SimulationRunManager(tmp_path / "results")
    manager.root_directory.mkdir(parents=True)
    manager.index_batch_pending_path.write_text("pid=stale\n", encoding="utf-8")
    other = SimulationRunManager(manager.root_directory)
    run_dir = other.create_run(_metadata("crash-recovery"))
    other.finalize_run(run_dir, _summary())

    found = manager.find_experiments(experiment_name="crash-recovery")
    assert len(found) == 1
    assert not manager.index_batch_pending_path.exists()


def test_run_batch_defers_result_index_rewrites_until_all_cases_finish(tmp_path, monkeypatch):
    import json
    from examples import run_experiment
    from experiments import run_manager as run_manager_module
    from tools.batch_experiment_manager import run_batch

    result_root = tmp_path / "runs"
    summary_root = tmp_path / "summaries"
    base_config = {
        "experiment_name": "batch-base",
        "map": {"source": "generated", "width": 3, "height": 3,
                "obstacle_ratio": 0.0, "name": "tiny"},
        "scenario": {"start_seed": 1, "connectivity": 4,
                     "require_distinct_starts": True, "require_same_component": True,
                     "agent_a_start": None, "agent_b_start": None},
        "algorithms": {
            "agent_a": {"name": "dfs", "handedness": "left"},
            "agent_b": {"name": "dfs", "handedness": "right"},
        },
        "simulation": {"max_steps": 2, "algorithm_seed": 1},
        "visualization": {"mode": "headless"},
        "recording": {"flush_every_steps": 16},
        "output": {"root_dir": str(result_root)},
    }
    base_path = tmp_path / "base.json"
    base_path.write_text(json.dumps(base_config), encoding="utf-8")
    batch_path = tmp_path / "batch.json"
    batch_path.write_text(json.dumps({
        "base_config": str(base_path),
        "maps": [None], "algorithm_pairs": [None], "seeds": [None],
        "summary_root_dir": str(summary_root),
    }), encoding="utf-8")

    def fake_run_from_config(config_path):
        config = json.loads(Path(config_path).read_text(encoding="utf-8"))
        manager = SimulationRunManager(config["output"]["root_dir"])
        metadata = {
            "experiment_name": config["experiment_name"], "map_id": "tiny",
            "algorithm_a": "dfs_L", "algorithm_b": "dfs_R",
            "algorithm_a_config": config["algorithms"]["agent_a"],
            "algorithm_b_config": config["algorithms"]["agent_b"],
            "map_width": 3, "map_height": 3, "map_free_cells": 9,
            "map_fingerprint": "test-fingerprint", "agent_a_start": [0, 0],
            "agent_b_start": [2, 2], "initial_distance": 4,
            "common_component_size_n": 9,
        }
        run_dir = manager.create_run(metadata)
        summary = {
            "status": "timeout", "success": False, "steps": 2,
            "steps_written": 3, "max_steps": 2, "initial_distance": 4,
            "final_distance": 4, "elapsed_seconds": 0.01,
            "started_at": "start", "finished_at": "finish",
            "agent_a": {}, "agent_b": {},
        }
        (run_dir / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        manager.finalize_run(run_dir, summary)
        return run_dir

    monkeypatch.setattr(run_experiment, "run_from_config", fake_run_from_config)
    writes = []
    original_write = run_manager_module.SimulationRunManager._write_index_locked

    def counted_write(self, records):
        writes.append((self.root_directory, len(records)))
        return original_write(self, records)

    monkeypatch.setattr(run_manager_module.SimulationRunManager, "_write_index_locked", counted_write)

    output = run_batch(batch_path)
    assert output.is_file()
    assert len(writes) == 1
    manager = SimulationRunManager(result_root)
    found = manager.find_experiments()
    assert len(found) == 1
    assert not manager.index_batch_pending_path.exists()
