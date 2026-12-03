from algorithms.random_walk import RandomWalkPolicy
from examples.run_experiment import _make_policy
from maps.map_generator import generate_empty_map
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.records import Action, CellState
from simulation.simulator import Simulator
from maps.grid_map import GridMap
import numpy as np


def _observation(grid_map, position=(1, 1), agent_id="A"):
    environment = Environment(grid_map)
    agent = Agent(agent_id, position)
    agent.update_observation(
        environment.observe(position, observer_id=agent_id, step=0)
    )
    return agent.decision_view(step=0)


def test_random_walk_only_selects_known_free_orthogonal_neighbors():
    grid = GridMap(np.array([
        [0, 1, 0],
        [1, 0, 0],
        [0, 0, 0],
    ], dtype=np.uint8))
    observation = _observation(grid, (1, 1))
    policy = RandomWalkPolicy()
    policy.reset(seed=7)

    actions = {policy.select_action(observation) for _ in range(100)}

    # At (1, 1), UP and LEFT are obstacles; DOWN and RIGHT are free.
    assert actions == {Action.DOWN, Action.RIGHT}


def test_random_walk_waits_when_no_known_free_neighbor_exists():
    grid = GridMap(np.array([
        [0, 1, 1],
        [1, 0, 1],
        [1, 1, 1],
    ], dtype=np.uint8))
    observation = _observation(grid, (1, 1))
    policy = RandomWalkPolicy()

    assert policy.select_action(observation) is Action.WAIT


def test_random_walk_is_reproducible_after_reset_with_same_seed():
    observation = _observation(generate_empty_map(3, 3), (1, 1))
    policy = RandomWalkPolicy()

    policy.reset(seed=12345)
    first_sequence = [policy.select_action(observation) for _ in range(40)]
    policy.reset(seed=12345)
    second_sequence = [policy.select_action(observation) for _ in range(40)]

    assert first_sequence == second_sequence
    assert set(first_sequence).issubset({Action.UP, Action.DOWN, Action.LEFT, Action.RIGHT})


def test_random_walk_does_not_use_visited_history_to_bias_candidates():
    observation = _observation(generate_empty_map(3, 3), (1, 1))
    policy = RandomWalkPolicy()
    policy.reset(seed=3)

    actions = [policy.select_action(observation) for _ in range(100)]

    # Revisits/backtracking are not penalized; all four free directions remain candidates.
    assert set(actions) == {Action.UP, Action.DOWN, Action.LEFT, Action.RIGHT}


def test_random_walk_is_registered_in_unified_experiment_runner():
    policy_a = _make_policy({"name": "random_walk"})
    policy_b = _make_policy({"name": "random_walk"})

    assert isinstance(policy_a, RandomWalkPolicy)
    assert isinstance(policy_b, RandomWalkPolicy)
    assert policy_a is not policy_b
    assert policy_a.get_config()["neighbor_selection"] == "uniform"


def test_simulator_assigns_reproducible_independent_random_walk_streams():
    grid = generate_empty_map(8, 8)

    def run_once():
        simulator = Simulator(
            grid,
            (0, 0),
            (7, 7),
            RandomWalkPolicy(),
            RandomWalkPolicy(),
            max_steps=20,
            algorithm_seed=2026,
        )
        simulator.run()
        return [
            (record.action_a, record.action_b)
            for record in simulator.step_records
            if record.action_a is not None
        ]

    assert run_once() == run_once()
