import json
import pytest

from maps.map_generator import generate_empty_map
from maps.generated_map_manager import save_generated_map
from simulation.records import Action, SimulationStatus
from simulation.recorder import SimulationRecorder
from simulation.simulator import Simulator
from experiments.run_manager import SimulationRunManager
from experiments.experiment_config import ExperimentConfig


class FixedPolicy:
    def __init__(self, action, name):
        self.action = action
        self.name = name

    def reset(self, seed=None):
        return None

    def get_config(self):
        return {"action": self.action.value}

    def select_action(self, observation):
        return self.action


def test_named_experiment_save_search_and_stream_records(tmp_path):
    manager = SimulationRunManager(tmp_path / "simulations")
    recorder = SimulationRecorder(manager)
    simulator = Simulator(
        generate_empty_map(5, 3),
        (1, 1),
        (3, 1),
        FixedPolicy(Action.RIGHT, "test_right"),
        FixedPolicy(Action.LEFT, "test_left"),
        max_steps=5,
        map_source="generated",
        map_id="open_5x3",
        scenario_id="scenario-test-key",
        experiment_name="crossing-smoke-test",
        algorithm_seed=2026,
        recorder=recorder,
    )

    summary = simulator.run()
    result_directory = recorder.run_directory

    assert summary.status is SimulationStatus.SUCCESS_SAME_CELL
    assert result_directory is not None
    assert (result_directory / "experiment_metadata.json").is_file()
    assert (result_directory / "map_snapshot.map").is_file()
    assert (result_directory / "steps.jsonl").is_file()
    assert (result_directory / "trajectory.csv").is_file()
    assert (result_directory / "summary.json").is_file()

    metadata = json.loads((result_directory / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert metadata["experiment_name"] == "crossing-smoke-test"
    assert metadata["run_id"]
    assert metadata["status"] == "success_same_cell"
    assert metadata["scenario_id"] == "scenario-test-key"

    loaded = manager.load_experiment("crossing-smoke-test", load_steps=True)
    assert len(loaded["steps"]) == 2
    assert loaded["steps"][-1].status is SimulationStatus.SUCCESS_SAME_CELL
    assert loaded["summary"]["success"] is True
    assert loaded["metadata"]["run_id"]

    matches = manager.find_experiments(
        "crossing-smoke-test", map_id="open_5x3", status="success_same_cell",
        agent_a_move_count=1,
    )
    assert len(matches) == 1
    assert manager.index_csv_path.is_file()
    assert manager.index_json_path.is_file()

    assert result_directory.parent.name == "crossing-smoke-test"
    assert result_directory.parent.parent.name == "open_5x3"
    assert result_directory.parent.parent.parent.name == "test_right__test_left"
    assert result_directory.parent.parent.parent.parent == tmp_path / "simulations"
    assert (result_directory / "steps.jsonl").read_text(encoding="utf-8").count("\n") == 2


def test_identical_experiment_conditions_create_separate_runs(tmp_path):
    manager = SimulationRunManager(tmp_path / "simulations")
    metadata = {
        "experiment_name": "same-condition",
        "map_source": "generated",
        "map_id": "map-a",
        "algorithm_a": "policy-a",
        "algorithm_b": "policy-b",
        "max_steps": 20,
    }
    first = manager.create_run(metadata)
    (first / "old_result_marker.txt").write_text("remove me", encoding="utf-8")
    second = manager.create_run(metadata)

    assert first != second
    assert (first / "old_result_marker.txt").is_file()
    saved = json.loads((second / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert saved["run_id"]
    assert len(manager.find_experiments("same-condition")) == 2


def test_different_conditions_under_same_name_are_kept(tmp_path):
    manager = SimulationRunManager(tmp_path / "simulations")
    first = manager.create_run({"experiment_name": "parameter-study", "map_id": "m1", "max_steps": 10})
    second = manager.create_run({"experiment_name": "parameter-study", "map_id": "m1", "max_steps": 20})
    assert first != second
    assert len(manager.find_experiments("parameter-study")) == 2


def test_generated_map_path_is_deterministic_for_identical_conditions(tmp_path):
    grid = generate_empty_map(5, 3)
    conditions = {"generator": "empty", "width": 5, "height": 3, "seed": None}
    first_path, first_id = save_generated_map(
        grid, tmp_path / "maps", map_name="small-map", generation_conditions=conditions
    )
    first_path.write_text("stale content", encoding="utf-8")
    second_path, second_id = save_generated_map(
        grid, tmp_path / "maps", map_name="small-map", generation_conditions=conditions
    )
    assert first_path == second_path
    assert first_id == second_id
    assert second_path.read_text(encoding="utf-8").startswith("type octile")


def test_generated_map_different_conditions_get_different_names(tmp_path):
    grid = generate_empty_map(5, 3)
    first, _ = save_generated_map(grid, tmp_path, map_name="map", generation_conditions={"seed": 1})
    second, _ = save_generated_map(grid, tmp_path, map_name="map", generation_conditions={"seed": 2})
    assert first != second


def test_chinese_experiment_name_is_preserved_in_result_folder(tmp_path):
    manager = SimulationRunManager(tmp_path / "simulations")
    result = manager.create_run({"experiment_name": "双智能体基线实验", "map_id": "map-a"})
    assert result.parent.name == "双智能体基线实验"
    assert result.parent.parent.name == "map-a"
    assert manager.find_experiments("双智能体基线实验")


def test_unified_default_experiment_config_is_valid():
    from pathlib import Path
    from experiments.experiment_config import ExperimentConfig

    project_root = Path(__file__).resolve().parents[1]
    config = ExperimentConfig.load(
        project_root / "configs" / "experiments" / "default_experiment.json"
    )
    assert config.experiment_name
    assert config.section("map")["source"] in {"generated", "simple_test", "movingai"}
    assert config.section("algorithms")["agent_a"]["name"]
    assert config.section("algorithms")["agent_b"]["name"]
    assert config.section("simulation").get("max_steps") in {"2n", None} or isinstance(
        config.section("simulation").get("max_steps"), int
    )


def test_experiment_config_accepts_dynamic_two_n_step_limit(tmp_path):
    from experiments.experiment_config import ExperimentConfig

    config = {
        "experiment_name": "dynamic-limit",
        "map": {
            "source": "generated", "width": 8, "height": 6,
            "obstacle_ratio": 0.2, "seed": 42,
        },
        "scenario": {"start_seed": 2026, "connectivity": 4},
        "algorithms": {
            "agent_a": {"name": "random_walk"},
            "agent_b": {"name": "random_walk"},
        },
        "simulation": {"max_steps": "2n", "algorithm_seed": 2026},
        "visualization": {"mode": "headless", "interval_ms": 180},
        "recording": {"flush_every_steps": 256},
        "output": {"root_dir": "results/experiments"},
    }
    path = tmp_path / "dynamic.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    loaded = ExperimentConfig.load(path)
    assert loaded.section("simulation")["max_steps"] == "2n"


def test_all_shipped_profiles_use_the_same_validated_schema():
    from pathlib import Path
    from experiments.experiment_config import ExperimentConfig

    profile_dir = Path(__file__).resolve().parents[1] / "configs" / "experiments"
    profiles = sorted(profile_dir.glob("*.json"))
    assert profiles
    for profile in profiles:
        config = ExperimentConfig.load(profile)
        assert config.experiment_name
        assert config.section("recording")["flush_every_steps"] > 0
        assert config.section("output")["root_dir"] == "results/experiments"
        assert config.section("visualization")["mode"] == "headless"


def test_result_search_uses_cached_index_without_recursive_rebuild(tmp_path, monkeypatch):
    manager = SimulationRunManager(tmp_path / "results")
    result = manager.create_run({
        "experiment_name": "cached-index",
        "map_id": "map-a",
        "algorithm_a": "dfs",
        "algorithm_b": "bfs",
        "algorithm_a_config": {"handedness": "left"},
        "algorithm_b_config": {"handedness": "right"},
        "algorithm_seed": 7,
        "max_steps": 100,
    })

    def unexpected_rebuild():
        raise AssertionError("Search should use the cached index, not scan result folders.")

    monkeypatch.setattr(manager, "rebuild_index", unexpected_rebuild)
    matches = manager.find_experiments("cached-index", map_id="map-a")
    assert len(matches) == 1
    assert matches[0]["relative_path"] == result.relative_to(manager.root_directory).as_posix()



def test_manual_initial_heading_is_rejected_from_algorithm_config():
    config = json.loads(
        json.dumps(ExperimentConfig.load("configs/experiments/default_experiment.json").data)
    )
    config["algorithms"]["agent_a"]["initial_heading"] = "up"
    with pytest.raises(ValueError, match="initial_heading is no longer supported"):
        ExperimentConfig._validate(config)
