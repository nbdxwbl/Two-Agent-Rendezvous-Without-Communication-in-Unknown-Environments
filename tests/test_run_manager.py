import json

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
    assert result.parent.parent.parent.name == "up_down"
    assert result.parent.parent.parent.parent.name == "dfs_L__short_dfs_R"
    metadata = json.loads((result / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert metadata["heading_pair"] == "up_down"
    assert metadata["agent_a_heading"] == "up"
    assert metadata["agent_b_heading"] == "down"
    indexed = manager.find_experiments(heading_pair="up_down")
    assert len(indexed) == 1
    assert indexed[0]["relative_path"].startswith("dfs_L__short_dfs_R/up_down/")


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
    assert run_dir.parent.parent.parent.name == "up_up"
    assert run_dir.parent.parent.parent.parent.name == "dfs_L__short_dfs_R"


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
        DepthFirstExplorationPolicy("right", "up"),
        DepthFirstExplorationPolicy("left", "down"),
        max_steps=1,
        recorder=recorder,
    )
    simulator.run()

    run_dir = recorder.run_directory
    assert run_dir is not None
    assert run_dir.parent.parent.parent.name == "up_down"
    assert run_dir.parent.parent.parent.parent.name == "dfs_R__dfs_L"
    metadata = json.loads((run_dir / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert metadata["heading_pair"] == "up_down"
    assert metadata["algorithm_a_config"]["initial_heading"] == "up"
    assert metadata["algorithm_b_config"]["initial_heading"] == "down"
