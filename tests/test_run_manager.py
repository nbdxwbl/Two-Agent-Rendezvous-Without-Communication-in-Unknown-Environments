import json
from pathlib import Path

from experiments.run_manager import SimulationRunManager


def test_result_algorithm_labels_use_short_names_and_uppercase_handedness(tmp_path):
    manager = SimulationRunManager(tmp_path / "results")
    result = manager.create_run({
        "experiment_name": "short-labels",
        "map_id": "map-a",
        "algorithm_a": "dfs",
        "algorithm_b": "short_dfs",
        "algorithm_a_config": {"handedness": "left", "initial_heading": "up"},
        "algorithm_b_config": {"handedness": "right", "initial_heading": "down"},
    })
    assert result.parent.parent.parent.name == "dfs_L__short_dfs_R"
    assert result.parent.parent.parent.parent == tmp_path / "results"
    metadata = json.loads((result / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert metadata["heading_pair"] == "up_down"
    assert metadata["agent_a_heading"] == "up"
    assert metadata["agent_b_heading"] == "down"
    indexed = manager.find_experiments(heading_pair="up_down")
    assert len(indexed) == 1
    assert indexed[0]["relative_path"].startswith("dfs_L__short_dfs_R/map-a/")


def test_heading_pair_is_indexed_but_not_used_as_a_directory_level(tmp_path):
    manager = SimulationRunManager(tmp_path / "results")
    common = {
        "experiment_name": "heading-layout",
        "map_id": "same-map",
        "algorithm_a": "dfs",
        "algorithm_b": "dfs",
        "algorithm_a_config": {"handedness": "left"},
        "algorithm_b_config": {"handedness": "right"},
    }
    up_up = manager.create_run({
        **common,
        "algorithm_a_config": {"handedness": "left", "initial_heading": "up"},
        "algorithm_b_config": {"handedness": "right", "initial_heading": "up"},
    })
    up_down = manager.create_run({
        **common,
        "algorithm_a_config": {"handedness": "left", "initial_heading": "up"},
        "algorithm_b_config": {"handedness": "right", "initial_heading": "down"},
    })

    assert up_up != up_down
    assert up_up.parent.parent.parent == up_down.parent.parent.parent
    assert up_up.parent.parent.parent.name == "dfs_L__dfs_R"
    assert up_up.parent.parent.parent.parent == tmp_path / "results"

    up_up_metadata = json.loads((up_up / "experiment_metadata.json").read_text(encoding="utf-8"))
    up_down_metadata = json.loads((up_down / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert up_up_metadata["heading_pair"] == "up_up"
    assert up_down_metadata["heading_pair"] == "up_down"
    assert len(manager.find_experiments(heading_pair="up_up")) == 1
    assert len(manager.find_experiments(heading_pair="up_down")) == 1


def test_metadata_and_result_path_store_full_short_direction_labels(tmp_path):
    from maps.map_generator import generate_empty_map
    from simulation.records import Action
    from simulation.recorder import SimulationRecorder
    from simulation.simulator import Simulator

    class LabeledWait:
        def __init__(self, name, handedness):
            self.name = name
            self.handedness = handedness
        def reset(self, seed=None):
            pass
        def get_config(self):
            return {"handedness": self.handedness}
        def select_action(self, observation):
            return Action.WAIT

    manager = SimulationRunManager(tmp_path / "results")
    recorder = SimulationRecorder(manager)
    simulator = Simulator(
        generate_empty_map(3, 2), (0, 0), (1, 0),
        LabeledWait("dfs", "left"), LabeledWait("short_dfs", "right"),
        max_steps=1, recorder=recorder,
    )
    simulator.run()
    run_dir = recorder.run_directory
    metadata = json.loads((run_dir / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert metadata["algorithm_a"] == "dfs_L"
    assert metadata["algorithm_b"] == "short_dfs_R"
    assert run_dir.parent.parent.parent.name == "dfs_L__short_dfs_R"
    assert run_dir.parent.parent.parent.parent == tmp_path / "results"


def test_simulator_result_path_separates_directional_policy_headings(tmp_path):
    from algorithms.dfs import DepthFirstExplorationPolicy
    from maps.map_generator import generate_empty_map
    from simulation.recorder import SimulationRecorder
    from simulation.simulator import Simulator

    manager = SimulationRunManager(tmp_path / "results")
    recorder = SimulationRecorder(manager)
    simulator = Simulator(
        generate_empty_map(4, 4),
        (0, 0),
        (3, 3),
        DepthFirstExplorationPolicy("right"),
        DepthFirstExplorationPolicy("left"),
        max_steps=1,
        algorithm_seed=6,
        recorder=recorder,
    )
    simulator.run()

    run_dir = recorder.run_directory
    assert run_dir is not None
    assert run_dir.parent.parent.parent.name == "dfs_R__dfs_L"
    assert run_dir.parent.parent.parent.parent == tmp_path / "results"
    metadata = json.loads((run_dir / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert metadata["heading_pair"] == "up_down"
    assert metadata["algorithm_a_config"]["initial_heading"] == "up"
    assert metadata["algorithm_b_config"]["initial_heading"] == "down"


def test_atomic_write_retries_transient_permission_error_and_cleans_temp_files(tmp_path, monkeypatch):
    import experiments.run_manager as run_manager_module

    target = tmp_path / "index.json"
    real_replace = run_manager_module.os.replace
    attempts = []

    def flaky_replace(source, destination):
        attempts.append((source, destination))
        if len(attempts) <= 2:
            raise PermissionError(13, "access denied", str(destination))
        return real_replace(source, destination)

    monkeypatch.setattr(run_manager_module.os, "replace", flaky_replace)
    monkeypatch.setattr(run_manager_module.time, "sleep", lambda _delay: None)

    SimulationRunManager._atomic_write_text(target, '{"ok": true}\n')

    assert target.read_text(encoding="utf-8") == '{"ok": true}\n'
    assert len(attempts) == 3
    assert not list(tmp_path.glob(".index.json.*.tmp"))


def test_index_write_failure_does_not_abort_run_and_is_rebuilt_later(tmp_path, monkeypatch):
    import experiments.run_manager as run_manager_module

    root = tmp_path / "results"
    manager = SimulationRunManager(root)
    real_replace = run_manager_module.os.replace

    def deny_json_index_replace(source, destination):
        if Path(destination).name == "experiment_index.json":
            raise PermissionError(13, "access denied", str(destination))
        return real_replace(source, destination)

    monkeypatch.setattr(run_manager_module.os, "replace", deny_json_index_replace)
    monkeypatch.setattr(run_manager_module.time, "sleep", lambda _delay: None)

    run_dir = manager.create_run({
        "experiment_name": "index-lock-recovery",
        "map_id": "map-lock-recovery",
        "algorithm_a": "dfs",
        "algorithm_b": "bfs",
    })

    assert run_dir.is_dir()
    assert (run_dir / "experiment_metadata.json").is_file()
    assert manager.index_dirty_path.is_file()

    monkeypatch.setattr(run_manager_module.os, "replace", real_replace)
    records = manager.find_experiments(experiment_name="index-lock-recovery")

    assert len(records) == 1
    assert records[0]["relative_path"] == run_dir.relative_to(root).as_posix()
    assert not manager.index_dirty_path.exists()


def test_concurrent_threads_keep_all_experiment_index_records(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    import csv

    root = tmp_path / "results"

    def create_one(index):
        manager = SimulationRunManager(root)
        return manager.create_run({
            "experiment_name": f"thread-case-{index}",
            "map_id": f"thread-map-{index}",
            "algorithm_a": "dfs",
            "algorithm_b": "bfs",
        })

    with ThreadPoolExecutor(max_workers=6) as pool:
        run_dirs = list(pool.map(create_one, range(18)))

    payload = json.loads((root / "experiment_index.json").read_text(encoding="utf-8"))
    assert payload["experiment_count"] == 18
    assert len({item["run_id"] for item in payload["experiments"]}) == 18
    assert all(path.is_dir() for path in run_dirs)
    with (root / "experiment_index.csv").open(
        "r", newline="", encoding="utf-8-sig"
    ) as handle:
        assert len(list(csv.DictReader(handle))) == 18


def test_concurrent_processes_keep_all_experiment_index_records(tmp_path):
    import os
    import subprocess
    import sys

    root = tmp_path / "results"
    script = (
        "import sys\n"
        "from experiments.run_manager import SimulationRunManager\n"
        "root, prefix = sys.argv[1], sys.argv[2]\n"
        "manager = SimulationRunManager(root)\n"
        "for index in range(5):\n"
        "    manager.create_run({\n"
        "        'experiment_name': f'{prefix}-case-{index}',\n"
        "        'map_id': f'{prefix}-map-{index}',\n"
        "        'algorithm_a': 'dfs', 'algorithm_b': 'bfs',\n"
        "    })\n"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1]) + os.pathsep + env.get("PYTHONPATH", "")
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(root), prefix],
            cwd=str(Path(__file__).resolve().parents[1]),
            env=env,
        )
        for prefix in ("process-a", "process-b")
    ]
    return_codes = [process.wait(timeout=60) for process in processes]

    assert return_codes == [0, 0]
    payload = json.loads((root / "experiment_index.json").read_text(encoding="utf-8"))
    assert payload["experiment_count"] == 10
    assert len({item["run_id"] for item in payload["experiments"]}) == 10


def test_locked_csv_index_is_nonfatal_when_json_index_is_saved(tmp_path, monkeypatch):
    import experiments.run_manager as run_manager_module
    import pytest

    root = tmp_path / "results"
    manager = SimulationRunManager(root)
    real_replace = run_manager_module.os.replace

    def deny_csv_index_replace(source, destination):
        if Path(destination).name == "experiment_index.csv":
            raise PermissionError(13, "sharing violation", str(destination))
        return real_replace(source, destination)

    monkeypatch.setattr(run_manager_module.os, "replace", deny_csv_index_replace)
    monkeypatch.setattr(run_manager_module.time, "sleep", lambda _delay: None)

    with pytest.warns(RuntimeWarning, match="CSV index is locked"):
        run_dir = manager.create_run({
            "experiment_name": "csv-index-lock",
            "map_id": "csv-index-lock-map",
            "algorithm_a": "dfs",
            "algorithm_b": "bfs",
        })

    payload = json.loads(manager.index_json_path.read_text(encoding="utf-8"))
    assert run_dir.is_dir()
    assert payload["experiment_count"] == 1
    assert payload["experiments"][0]["experiment_name"] == "csv-index-lock"
