import json

from experiments.run_manager import SimulationRunManager


def test_result_algorithm_labels_use_short_names_and_uppercase_handedness(tmp_path):
    manager = SimulationRunManager(tmp_path / "results")
    result = manager.create_run({
        "experiment_name": "short-labels",
        "map_id": "map-a",
        "algorithm_a": "dfs",
        "algorithm_b": "short_dfs",
        "algorithm_a_config": {"handedness": "left"},
        "algorithm_b_config": {"handedness": "right"},
    })
    assert result.parent.parent.parent.name == "dfs_L__short_dfs_R"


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
