from __future__ import annotations

import json
from pathlib import Path

from maps.map_generator import generate_empty_map
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.movement import resolve_action
from simulation.records import Action, CellState
from simulation.snapshots import PackedTrajectory, StepCountIndex


def _observe(agent: Agent, environment: Environment, step: int) -> None:
    agent.update_observation(
        environment.observe(agent.position, observer_id=agent.agent_id, step=step)
    )


def test_sparse_step_count_index_keeps_only_change_points_and_historical_values():
    index = StepCountIndex((0, 1))
    for step in range(1, 1001):
        index.append(step, 1)
    assert len(index) == 1
    assert index.at_or_before(0) == 1
    assert index.at_or_before(500) == 1
    index.append(1001, 2)
    assert len(index) == 2
    assert index.at_or_before(1000) == 1
    assert index.at_or_before(1001) == 2


def test_summary_only_agent_uses_packed_trajectory_but_keeps_sequence_semantics():
    environment = Environment(generate_empty_map(3, 1))
    agent = Agent("A", (0, 0), retain_history=False)
    _observe(agent, environment, 0)

    assert isinstance(agent.trajectory, PackedTrajectory)
    old_view = agent.decision_view(0)
    result = resolve_action(environment, "A", agent.position, Action.RIGHT)
    agent.apply_action_result(result)
    _observe(agent, environment, 1)

    assert len(agent.trajectory) == 2
    assert agent.trajectory[0] == (0, 0)
    assert agent.trajectory[-1] == (1, 0)
    assert agent.trajectory[:] == ((0, 0), (1, 0))
    assert tuple(old_view.trajectory) == ((0, 0),)
    assert agent.observation_history == []
    assert agent.action_history == []


def test_full_history_mode_keeps_legacy_list_trajectory():
    agent = Agent("A", (0, 0), retain_history=True)
    assert isinstance(agent.trajectory, list)


def test_sparse_count_indexes_preserve_old_decision_snapshots_after_waits():
    environment = Environment(generate_empty_map(3, 2))
    agent = Agent("A", (1, 1), retain_history=False)
    _observe(agent, environment, 0)
    old = agent.decision_view(0)
    initial_known = len(old.known_cells)
    initial_visited = len(old.visited_cells)

    for step in range(1, 501):
        result = resolve_action(environment, "A", agent.position, Action.WAIT)
        agent.apply_action_result(result)
        _observe(agent, environment, step)

    assert len(agent._known_count_by_step) == 1
    assert len(agent._visited_count_by_step) == 1
    assert len(old.known_cells) == initial_known
    assert len(old.visited_cells) == initial_visited == 1
    assert len(agent.decision_view(500).trajectory) == 501


def test_visit_count_snapshots_remain_time_consistent_with_packed_trajectory():
    environment = Environment(generate_empty_map(3, 1))
    agent = Agent("A", (0, 0), retain_history=False)
    _observe(agent, environment, 0)
    initial = agent.decision_view(0)

    right = resolve_action(environment, "A", agent.position, Action.RIGHT)
    agent.apply_action_result(right)
    _observe(agent, environment, 1)
    after_right = agent.decision_view(1)

    left = resolve_action(environment, "A", agent.position, Action.LEFT)
    agent.apply_action_result(left)
    _observe(agent, environment, 2)
    after_return = agent.decision_view(2)

    assert dict(initial.visit_counts) == {(0, 0): 1}
    assert dict(after_right.visit_counts) == {(0, 0): 1, (1, 0): 1}
    assert dict(after_return.visit_counts) == {(0, 0): 2, (1, 0): 1}
    assert tuple(initial.trajectory) == ((0, 0),)
    assert tuple(after_right.trajectory) == ((0, 0), (1, 0))
    assert tuple(after_return.trajectory) == ((0, 0), (1, 0), (0, 0))


def test_recorder_batches_jsonl_and_csv_writes_and_flushes_partial_tail(tmp_path):
    from experiments.run_manager import SimulationRunManager
    from simulation.recorder import SimulationRecorder
    from simulation.simulator import Simulator

    class WaitPolicy:
        name = "wait"

        def reset(self, seed=None):
            pass

        def select_action(self, observation):
            return Action.WAIT

    recorder = SimulationRecorder(
        SimulationRunManager(tmp_path / "results"), flush_every_steps=3
    )
    simulator = Simulator(
        generate_empty_map(5, 2), (0, 0), (4, 1),
        WaitPolicy(), WaitPolicy(), max_steps=4,
        recorder=recorder, retain_history=False,
    )
    simulator.initialize()
    assert recorder.steps_written == 1
    assert len(recorder._pending_step_lines) == 1
    assert (recorder.run_directory / "steps.jsonl").read_text(encoding="utf-8") == ""

    simulator.step()
    assert len(recorder._pending_step_lines) == 2
    simulator.step()
    assert len(recorder._pending_step_lines) == 0
    assert len((recorder.run_directory / "steps.jsonl").read_text(encoding="utf-8").splitlines()) == 3

    summary = simulator.run()
    assert summary.steps == 4
    assert recorder.steps_written == 5  # Includes the initial step-zero record.
    assert len((recorder.run_directory / "steps.jsonl").read_text(encoding="utf-8").splitlines()) == 5
    csv_lines = (recorder.run_directory / "trajectory.csv").read_text(encoding="utf-8-sig").splitlines()
    assert len(csv_lines) == 6  # Header plus five records.


def test_recorder_abort_flushes_buffered_records(tmp_path):
    from experiments.run_manager import SimulationRunManager
    from simulation.recorder import SimulationRecorder
    from simulation.simulator import Simulator

    class WaitPolicy:
        name = "wait"

        def reset(self, seed=None):
            pass

        def select_action(self, observation):
            return Action.WAIT

    recorder = SimulationRecorder(
        SimulationRunManager(tmp_path / "results"), flush_every_steps=100
    )
    simulator = Simulator(
        generate_empty_map(4, 2), (0, 0), (3, 1),
        WaitPolicy(), WaitPolicy(), max_steps=10,
        recorder=recorder, retain_history=False,
    )
    simulator.initialize()
    simulator.step()
    run_directory = recorder.run_directory
    assert run_directory is not None
    assert len(recorder._pending_step_lines) == 2
    recorder.abort(RuntimeError("test interruption"))
    assert len((run_directory / "steps.jsonl").read_text(encoding="utf-8").splitlines()) == 2
    metadata = json.loads((run_directory / "experiment_metadata.json").read_text(encoding="utf-8"))
    assert metadata["status"] == "interrupted"
    assert metadata["steps_written"] == 2


def test_repeated_visit_events_switch_to_compact_storage_in_summary_only_mode():
    from simulation.snapshots import PackedVisitEvents

    environment = Environment(generate_empty_map(2, 1))
    agent = Agent("A", (0, 0), retain_history=False)
    _observe(agent, environment, 0)
    for step in range(1, 31):
        action = Action.RIGHT if step % 2 else Action.LEFT
        result = resolve_action(environment, "A", agent.position, action)
        agent.apply_action_result(result)
        _observe(agent, environment, step)

    assert isinstance(agent._visit_count_events[(0, 0)], PackedVisitEvents)
    assert isinstance(agent._visit_count_events[(1, 0)], PackedVisitEvents)
    counts = dict(agent.decision_view(30).visit_counts)
    assert counts == {(0, 0): 16, (1, 0): 15}
    assert dict(agent.decision_view(10).visit_counts) == {(0, 0): 6, (1, 0): 5}
