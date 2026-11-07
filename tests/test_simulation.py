import pytest

from maps.grid_map import GridMap
from maps.map_generator import generate_empty_map
from simulation.environment import Environment
from simulation.records import Action, ActionOutcome, CellState, SimulationStatus
from simulation.simulator import Simulator


class FixedPolicy:
    def __init__(self, action, name="fixed"):
        self.action = action
        self.name = name
        self.calls = []

    def reset(self, seed=None):
        self.calls = []

    def select_action(self, observation):
        self.calls.append(observation)
        return self.action


class SequencePolicy:
    name = "sequence"

    def __init__(self, actions):
        self.actions = list(actions)
        self.index = 0

    def reset(self, seed=None):
        self.index = 0

    def select_action(self, observation):
        action = self.actions[min(self.index, len(self.actions) - 1)]
        self.index += 1
        return action


def test_observation_is_exactly_five_cells_and_reports_boundaries():
    grid_map = generate_empty_map(3, 3)
    grid_map.grid[0, 1] = 1
    observation = Environment(grid_map).observe((0, 0), observer_id="A", step=0)

    assert [cell.position for cell in observation.cells] == [
        (0, 0), (0, -1), (1, 0), (0, 1), (-1, 0)
    ]
    states = {cell.position: cell.state for cell in observation.cells}
    assert states[(0, 0)] is CellState.FREE
    assert states[(0, -1)] is CellState.BOUNDARY
    assert states[(-1, 0)] is CellState.BOUNDARY
    assert states[(1, 0)] is CellState.OBSTACLE
    assert states[(0, 1)] is CellState.FREE


def test_both_agents_moving_to_same_free_target_succeeds():
    grid_map = generate_empty_map(5, 3)
    policy_a = FixedPolicy(Action.RIGHT, "right")
    policy_b = FixedPolicy(Action.LEFT, "left")
    simulator = Simulator(
        grid_map, (1, 1), (3, 1), policy_a, policy_b, max_steps=5
    )

    summary = simulator.run()

    assert summary.status is SimulationStatus.SUCCESS_SAME_CELL
    assert summary.steps == 1
    assert simulator.agent_a.position == simulator.agent_b.position == (2, 1)
    assert simulator.step_records[-1].event == "same_cell_rendezvous"
    assert policy_a.calls[0].step == policy_b.calls[0].step == 0
    assert policy_a.calls[0].position == (1, 1)
    assert policy_b.calls[0].position == (3, 1)


def test_adjacent_agents_are_successful_after_synchronous_step():
    grid_map = generate_empty_map(5, 3)
    simulator = Simulator(
        grid_map,
        (1, 1),
        (3, 1),
        FixedPolicy(Action.RIGHT),
        FixedPolicy(Action.WAIT),
        max_steps=5,
    )

    summary = simulator.run()

    assert summary.status is SimulationStatus.SUCCESS_ADJACENT
    assert summary.final_distance == 1


def test_initial_adjacency_terminates_before_policy_decisions():
    policy_a = FixedPolicy(Action.WAIT)
    policy_b = FixedPolicy(Action.WAIT)
    simulator = Simulator(
        generate_empty_map(3, 2), (0, 0), (1, 0), policy_a, policy_b, max_steps=10
    )

    summary = simulator.run()

    assert summary.status is SimulationStatus.SUCCESS_ADJACENT
    assert summary.steps == 0
    assert not policy_a.calls
    assert not policy_b.calls


def test_boundary_attempt_stays_in_place_and_is_recorded():
    simulator = Simulator(
        generate_empty_map(3, 3),
        (0, 0),
        (2, 2),
        FixedPolicy(Action.LEFT),
        FixedPolicy(Action.WAIT),
        max_steps=1,
    )

    summary = simulator.run()
    record = simulator.step_records[1]

    assert record.result_a.outcome is ActionOutcome.BLOCKED_BOUNDARY
    assert record.result_a.block_reason == "BLOCKED_BOUNDARY"
    assert record.position_a_after == (0, 0)
    assert simulator.agent_a.known_map[(-1, 0)] is CellState.BOUNDARY
    assert summary.status is SimulationStatus.TIMEOUT
    assert summary.agent_a["blocked_boundary_count"] == 1


def test_obstacle_attempt_stays_in_place_and_is_recorded():
    grid = generate_empty_map(3, 3).grid
    grid[0, 1] = 1
    grid_map = GridMap(grid)
    simulator = Simulator(
        grid_map,
        (0, 0),
        (2, 2),
        FixedPolicy(Action.RIGHT),
        FixedPolicy(Action.WAIT),
        max_steps=1,
    )

    summary = simulator.run()
    result = simulator.step_records[1].result_a

    assert result.outcome is ActionOutcome.BLOCKED_OBSTACLE
    assert result.block_reason == "BLOCKED_OBSTACLE"
    assert result.final_position == (0, 0)
    assert summary.agent_a["blocked_obstacle_count"] == 1


def test_two_agents_cannot_rendezvous_through_a_shared_obstacle_target():
    grid = generate_empty_map(3, 3).grid
    grid[1, 1] = 1
    simulator = Simulator(
        GridMap(grid),
        (0, 1),
        (2, 1),
        FixedPolicy(Action.RIGHT),
        FixedPolicy(Action.LEFT),
        max_steps=1,
    )

    summary = simulator.run()

    assert summary.status is SimulationStatus.TIMEOUT
    assert simulator.agent_a.position == (0, 1)
    assert simulator.agent_b.position == (2, 1)
    assert simulator.step_records[1].result_a.outcome is ActionOutcome.BLOCKED_OBSTACLE
    assert simulator.step_records[1].result_b.outcome is ActionOutcome.BLOCKED_OBSTACLE


def test_different_connected_components_are_marked_unreachable_without_running_policy():
    grid = GridMap([[0, 1, 0], [0, 1, 0]])
    policy_a = FixedPolicy(Action.WAIT)
    policy_b = FixedPolicy(Action.WAIT)
    simulator = Simulator(grid, (0, 0), (2, 0), policy_a, policy_b, max_steps=20)

    summary = simulator.run()

    assert summary.status is SimulationStatus.UNREACHABLE
    assert summary.steps == 0
    assert not policy_a.calls
    assert not policy_b.calls


def test_zero_step_limit_times_out_after_initial_observation():
    simulator = Simulator(
        generate_empty_map(4, 2),
        (0, 0),
        (3, 1),
        FixedPolicy(Action.WAIT),
        FixedPolicy(Action.WAIT),
        max_steps=0,
    )

    summary = simulator.run()

    assert summary.status is SimulationStatus.TIMEOUT
    assert summary.steps == 0


def test_same_start_position_is_immediate_success_when_allowed_by_model():
    simulator = Simulator(
        generate_empty_map(2, 2),
        (0, 0),
        (0, 0),
        FixedPolicy(Action.WAIT),
        FixedPolicy(Action.WAIT),
        max_steps=10,
    )

    summary = simulator.run()

    assert summary.status is SimulationStatus.SUCCESS_SAME_CELL
    assert summary.steps == 0


def test_step_method_supports_manual_single_step_debugging():
    simulator = Simulator(
        generate_empty_map(5, 3),
        (1, 1),
        (3, 1),
        SequencePolicy([Action.RIGHT, Action.RIGHT]),
        SequencePolicy([Action.LEFT, Action.LEFT]),
        max_steps=5,
    )

    initial = simulator.initialize()
    assert initial.step == 0
    first = simulator.step()

    assert first.step == 1
    assert first.status is SimulationStatus.SUCCESS_SAME_CELL
    assert simulator.step() is None


def test_from_scenario_rejects_map_fingerprint_mismatch():
    from experiments.scenario_manager import ScenarioManager

    original = generate_empty_map(4, 3)
    scenario = ScenarioManager("unused").create_scenario(
        original,
        scenario_id="SCN_TEST_SIM",
        map_id="test_map",
        map_source="generated",
        agent_a_start=(0, 0),
        agent_b_start=(3, 2),
        require_same_component=True,
    )
    changed = generate_empty_map(4, 3)
    changed.grid[1, 1] = 1

    try:
        Simulator.from_scenario(
            changed, scenario, FixedPolicy(Action.WAIT), FixedPolicy(Action.WAIT)
        )
    except ValueError as exc:
        assert "fingerprint" in str(exc).lower()
    else:
        raise AssertionError("A changed map must not be accepted for a saved scenario.")


def test_same_strategy_instance_is_rejected_to_prevent_shared_policy_state():
    shared_policy = FixedPolicy(Action.WAIT)
    try:
        Simulator(
            generate_empty_map(3, 3),
            (0, 0),
            (2, 2),
            shared_policy,
            shared_policy,
            max_steps=2,
        )
    except ValueError as exc:
        assert "separate strategy instances" in str(exc)
    else:
        raise AssertionError("The same stateful policy object must not be shared by A and B.")


def test_dynamic_two_n_step_limit_uses_shared_true_component_size_only():
    # Two connected 2x2 rooms/components: A and B share the left component (4 cells),
    # while a separate 3-cell component must not inflate n.
    grid = GridMap([
        [0, 0, 1, 0, 0],
        [0, 0, 1, 0, 1],
    ])
    simulator = Simulator(
        grid, (0, 0), (1, 1),
        FixedPolicy(Action.WAIT), FixedPolicy(Action.WAIT),
        max_steps="2n",
    )
    assert simulator.common_component_size == 4
    assert simulator.max_steps == 8
    assert simulator.step_limit_rule == "2n"

    simulator.initialize()
    metadata = simulator._run_metadata()
    assert metadata["common_component_size_n"] == 4
    assert metadata["max_steps"] == 8
    assert metadata["step_limit_rule"] == "2n"


def test_dynamic_two_n_limit_is_zero_for_disconnected_starts_and_unreachable_wins():
    grid = GridMap([[0, 1, 0], [0, 1, 0]])
    simulator = Simulator(
        grid, (0, 0), (2, 0),
        FixedPolicy(Action.WAIT), FixedPolicy(Action.WAIT),
        max_steps="2n",
    )
    assert simulator.common_component_size is None
    assert simulator.max_steps == 0
    summary = simulator.run()
    assert summary.status is SimulationStatus.UNREACHABLE


def test_fixed_step_limit_remains_available_as_explicit_override():
    simulator = Simulator(
        generate_empty_map(4, 2), (0, 0), (3, 1),
        FixedPolicy(Action.WAIT), FixedPolicy(Action.WAIT),
        max_steps=7,
    )
    assert simulator.max_steps == 7
    assert simulator.step_limit_rule == "fixed"


def test_streaming_mode_can_disable_duplicate_in_memory_history(tmp_path):
    from experiments.run_manager import SimulationRunManager
    from simulation.recorder import SimulationRecorder

    recorder = SimulationRecorder(SimulationRunManager(tmp_path / "results"))
    simulator = Simulator(
        generate_empty_map(4, 2),
        (0, 0),
        (3, 0),
        FixedPolicy(Action.RIGHT),
        FixedPolicy(Action.LEFT),
        max_steps=4,
        recorder=recorder,
        retain_history=False,
    )
    summary = simulator.run()
    assert summary.status.is_success
    assert simulator.step_records == []
    assert simulator.agent_a.observation_history == []
    assert simulator.agent_a.action_history == []
    assert simulator.agent_a.blocked_actions == []
    assert len(simulator.agent_a.trajectory) == summary.steps + 1
    with pytest.raises(RuntimeError, match="retention is disabled"):
        list(simulator.iter_history())
    assert recorder.run_directory is not None
    lines = (recorder.run_directory / "steps.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == summary.steps + 1
    assert (recorder.run_directory / "trajectory.csv").is_file()


def test_clear_diagonal_agents_are_successful_at_initialization():
    simulator = Simulator(
        generate_empty_map(3, 3),
        (0, 0),
        (1, 1),
        FixedPolicy(Action.WAIT),
        FixedPolicy(Action.WAIT),
        max_steps=5,
    )
    summary = simulator.run()
    assert summary.status is SimulationStatus.SUCCESS_DIAGONAL
    assert summary.success is True
    assert summary.steps == 0
    assert simulator.step_records[0].event == "initial_diagonal_rendezvous"


def test_diagonal_rendezvous_is_blocked_if_either_side_cell_is_a_wall():
    grid = generate_empty_map(3, 3).grid
    grid[0, 1] = 1  # Side cell (1, 0) blocks the diagonal from (0, 0) to (1, 1).
    simulator = Simulator(
        GridMap(grid),
        (0, 0),
        (1, 1),
        FixedPolicy(Action.WAIT),
        FixedPolicy(Action.WAIT),
        max_steps=1,
    )
    summary = simulator.run()
    assert summary.status is SimulationStatus.TIMEOUT
    assert summary.success is False


def test_agents_can_rendezvous_diagonally_after_a_joint_step():
    simulator = Simulator(
        generate_empty_map(3, 2),
        (0, 0),
        (2, 1),
        FixedPolicy(Action.RIGHT),
        FixedPolicy(Action.WAIT),
        max_steps=3,
    )
    summary = simulator.run()
    assert summary.status is SimulationStatus.SUCCESS_DIAGONAL
    assert summary.steps == 1
    assert simulator.step_records[-1].event == "diagonal_rendezvous"
