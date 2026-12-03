from __future__ import annotations

import numpy as np

from algorithms.bfs import BreadthFirstExplorationPolicy
from algorithms.dfs import DepthFirstExplorationPolicy
from examples.run_experiment import _make_policy
from maps.grid_map import GridMap
from maps.map_generator import generate_empty_map
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.movement import resolve_action
from simulation.records import Action
from tests.heading_helpers import with_heading


def _observation(grid_map, position=(2, 2), agent_id="A", step=0):
    environment = Environment(grid_map)
    agent = Agent(agent_id, position)
    agent.update_observation(environment.observe(position, observer_id=agent_id, step=step))
    return agent.decision_view(step)


def _run_single_agent(policy, grid_map, start, max_steps=2000):
    environment = Environment(grid_map)
    agent = Agent("A", start)
    agent.update_observation(environment.observe(start, observer_id="A", step=0))
    policy.reset(seed=17)
    for step in range(max_steps):
        if policy.is_complete:
            break
        observation = agent.decision_view(step)
        action = policy.select_action(observation)
        if action is Action.WAIT and policy.is_complete:
            break
        result = resolve_action(environment, "A", agent.position, action)
        agent.apply_action_result(result)
        next_step = step + 1
        agent.update_observation(
            environment.observe(agent.position, observer_id="A", step=next_step)
        )
    return agent, policy


def test_dfs_moves_straight_before_first_wall_contact():
    observation = _observation(generate_empty_map(5, 5))
    assert with_heading(DepthFirstExplorationPolicy("left"), "up").select_action(observation) is Action.UP
    assert with_heading(DepthFirstExplorationPolicy("right"), "up").select_action(observation) is Action.UP
    assert with_heading(DepthFirstExplorationPolicy("left"), "right").select_action(observation) is Action.RIGHT
    assert with_heading(DepthFirstExplorationPolicy("right"), "right").select_action(observation) is Action.RIGHT


def test_dfs_turns_away_from_front_wall_to_establish_hand_side():
    grid = np.zeros((5, 5), dtype=np.uint8)
    grid[1, 2] = 1  # wall immediately ahead of (2, 2), heading UP
    observation = _observation(GridMap(grid), position=(2, 2))
    left = with_heading(DepthFirstExplorationPolicy("left"), "up")
    right = with_heading(DepthFirstExplorationPolicy("right"), "up")
    assert left.select_action(observation) is Action.RIGHT
    assert right.select_action(observation) is Action.LEFT
    assert left.wall_contacted and right.wall_contacted



def test_dfs_root_can_explore_backward_when_no_parent_exists():
    grid_map = GridMap(np.array([[1], [0], [0]], dtype=np.uint8))
    observation = _observation(grid_map, position=(0, 1))
    # Heading UP: LEFT, FORWARD and RIGHT are blocked; BACK is the only exit.
    policy = with_heading(DepthFirstExplorationPolicy("left"), "up")
    assert policy.select_action(observation) is Action.DOWN

def test_bfs_moves_straight_before_first_wall_contact():
    observation = _observation(generate_empty_map(5, 5))
    assert with_heading(BreadthFirstExplorationPolicy("left"), "up").select_action(observation) is Action.UP
    assert with_heading(BreadthFirstExplorationPolicy("right"), "up").select_action(observation) is Action.UP
    assert with_heading(BreadthFirstExplorationPolicy("left"), "right").select_action(observation) is Action.RIGHT
    assert with_heading(BreadthFirstExplorationPolicy("right"), "right").select_action(observation) is Action.RIGHT


def test_bfs_turns_away_from_front_wall_to_establish_hand_side():
    grid = np.zeros((5, 5), dtype=np.uint8)
    grid[1, 2] = 1
    observation = _observation(GridMap(grid), position=(2, 2))
    left = with_heading(BreadthFirstExplorationPolicy("left"), "up")
    right = with_heading(BreadthFirstExplorationPolicy("right"), "up")
    assert left.select_action(observation) is Action.RIGHT
    assert right.select_action(observation) is Action.LEFT
    assert left.wall_contacted and right.wall_contacted


def test_existing_hand_side_wall_activates_wall_following_without_turning():
    grid = np.zeros((5, 5), dtype=np.uint8)
    grid[2, 1] = 1  # wall immediately to the left while heading UP
    observation = _observation(GridMap(grid), position=(2, 2))
    dfs = with_heading(DepthFirstExplorationPolicy("left"), "up")
    bfs = with_heading(BreadthFirstExplorationPolicy("left"), "up")
    assert dfs.select_action(observation) is Action.UP
    assert bfs.select_action(observation) is Action.UP
    assert dfs.wall_contacted and bfs.wall_contacted


def test_left_hand_alignment_keeps_a_continuous_front_wall_on_the_left():
    grid = np.zeros((5, 5), dtype=np.uint8)
    grid[1, 1:4] = 1  # continuous horizontal wall
    environment = Environment(GridMap(grid))
    agent = Agent("A", (2, 2))
    agent.update_observation(environment.observe(agent.position, observer_id="A", step=0))
    policy = with_heading(DepthFirstExplorationPolicy("left"), "up")
    action = policy.select_action(agent.decision_view(0))
    assert action is Action.RIGHT
    result = resolve_action(environment, "A", agent.position, action)
    agent.apply_action_result(result)
    agent.update_observation(environment.observe(agent.position, observer_id="A", step=1))
    next_action = policy.select_action(agent.decision_view(1))
    assert next_action is Action.RIGHT  # continue along the wall
    assert agent.decision_view(1).known_map[(3, 1)].name == "OBSTACLE"


def test_dfs_uses_parent_stack_to_backtrack_and_cover_connected_map():
    grid_map = generate_empty_map(5, 5)
    agent, policy = _run_single_agent(with_heading(DepthFirstExplorationPolicy("left"), "up"), grid_map, (2, 2))
    assert policy.is_complete
    assert agent.visited_cells == set(grid_map.free_positions())
    assert len(policy.parent_map) == grid_map.free_cell_count
    assert len(policy.search_stack) == 1


def test_bfs_separates_queue_expansion_from_physical_path_and_covers_map():
    grid_map = generate_empty_map(5, 5)
    agent, policy = _run_single_agent(with_heading(BreadthFirstExplorationPolicy("left"), "up"), grid_map, (2, 2))
    assert policy.is_complete
    assert agent.visited_cells == set(grid_map.free_positions())
    assert len(policy.parent_map) == grid_map.free_cell_count
    # Physical movement includes travel between queued nodes, not just queue insertions.
    assert agent.move_count >= grid_map.free_cell_count - 1


def test_dfs_and_bfs_keep_private_independent_search_state():
    left = DepthFirstExplorationPolicy("left")
    right = DepthFirstExplorationPolicy("right")
    observation_a = _observation(generate_empty_map(5, 5), agent_id="A")
    observation_b = _observation(generate_empty_map(5, 5), agent_id="B")
    left.select_action(observation_a)
    right.select_action(observation_b)
    assert left._discovered is not right._discovered
    assert left._stack is not right._stack

    bfs_a = BreadthFirstExplorationPolicy("left")
    bfs_b = BreadthFirstExplorationPolicy("right")
    bfs_a.select_action(observation_a)
    bfs_b.select_action(observation_b)
    assert bfs_a._queue is not bfs_b._queue
    assert bfs_a._approach_seen is not bfs_b._approach_seen
    assert bfs_a._discovered is not bfs_b._discovered


def test_bfs_and_dfs_are_registered_in_experiment_factory():
    assert isinstance(_make_policy({"name": "dfs_left"}), DepthFirstExplorationPolicy)
    assert isinstance(_make_policy({"name": "dfs", "handedness": "right"}), DepthFirstExplorationPolicy)
    assert isinstance(_make_policy({"name": "bfs_left"}), BreadthFirstExplorationPolicy)
    assert isinstance(_make_policy({"name": "bfs", "handedness": "right"}), BreadthFirstExplorationPolicy)


def test_policy_config_records_orientation_and_priority():
    dfs_policy = with_heading(DepthFirstExplorationPolicy("right"), "left")
    bfs_policy = with_heading(BreadthFirstExplorationPolicy("left"), "down")
    dfs = dfs_policy.get_config()
    bfs = bfs_policy.get_config()
    assert dfs["branch_order"] == "right_forward_left"
    assert dfs["initial_heading"] == "left"
    assert dfs["initial_motion"] == "straight_until_front_wall_or_known_loop"
    assert bfs["neighbor_order"] == "left_forward_right_back"
    assert bfs["initial_heading"] == "down"
    assert bfs["initial_motion"] == "straight_until_front_wall_or_known_loop"



def test_each_agent_samples_initial_heading_from_its_own_algorithm_seed():
    from simulation.simulator import Simulator

    grid_map = generate_empty_map(4, 4)
    agent_a_policy = DepthFirstExplorationPolicy("left")
    agent_b_policy = DepthFirstExplorationPolicy("right")
    simulator = Simulator(
        grid_map,
        (0, 0),
        (3, 3),
        agent_a_policy,
        agent_b_policy,
        max_steps=1,
        algorithm_seed=6,
    )
    simulator.initialize()

    # A uses seed 6; B uses seed 7. Their independently sampled headings
    # are UP and DOWN, and are repeatable when the algorithm seed is reused.
    assert agent_a_policy.initial_heading is Action.UP
    assert agent_b_policy.initial_heading is Action.DOWN

    repeated_a = DepthFirstExplorationPolicy("left")
    repeated_b = DepthFirstExplorationPolicy("right")
    repeated = Simulator(
        grid_map, (0, 0), (3, 3), repeated_a, repeated_b,
        max_steps=1, algorithm_seed=6,
    )
    repeated.initialize()
    assert repeated_a.initial_heading is agent_a_policy.initial_heading
    assert repeated_b.initial_heading is agent_b_policy.initial_heading




def test_every_directional_algorithm_family_uses_the_algorithm_seed():
    from algorithms.away import Away
    from algorithms.cut_dfs import CutDFS
    from algorithms.edge import Edge
    from algorithms.explore_edge import ExploreEdge
    from algorithms.greedy_frontier import GreedyFrontierExplorationPolicy
    from algorithms.info_frontier import InformationGainFrontierPolicy
    from algorithms.latency_frontier import LatencyFrontierPolicy
    from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS

    policies = [
        DepthFirstExplorationPolicy("left"),
        BreadthFirstExplorationPolicy("right"),
        ShortestBacktrackingDFS("left"),
        CutDFS("right"),
        Edge("left"),
        ExploreEdge("right"),
        Away("left"),
        GreedyFrontierExplorationPolicy("right"),
        InformationGainFrontierPolicy("left"),
        LatencyFrontierPolicy("right"),
    ]
    for policy in policies:
        policy.reset(seed=6)
        assert policy.initial_heading is Action.UP, policy.name
        policy.reset(seed=7)
        assert policy.initial_heading is Action.DOWN, policy.name


def test_eight_cell_ring_heading_is_reproducibly_sampled_from_agent_seed():
    from pathlib import Path
    from maps.map_loader import load_movingai_map
    from simulation.records import SimulationStatus
    from simulation.simulator import Simulator

    ring_path = (
        Path(__file__).resolve().parents[1]
        / "maps" / "benchmarks" / "simple_test_maps" / "maps"
        / "02_rendezvous" / "eight_cell_ring_w3_h3.map"
    )
    grid_map = load_movingai_map(ring_path)
    assert grid_map.free_cell_count == 8
    assert len(grid_map.connected_components(4)) == 1

    for policy_type in (DepthFirstExplorationPolicy, BreadthFirstExplorationPolicy):
        same_direction = Simulator(
            grid_map,
            (1, 0),
            (1, 2),
            policy_type("left"),
            policy_type("right"),
            max_steps=80,
            algorithm_seed=2026,
        )
        same_summary = same_direction.run()
        assert same_summary.status is SimulationStatus.TIMEOUT
        assert same_direction.agent_a is not None and same_direction.agent_b is not None
        assert len(same_direction.agent_a.visited_cells) == 8
        assert len(same_direction.agent_b.visited_cells) == 8

        calibrated = Simulator(
            grid_map,
            (1, 0),
            (1, 2),
            policy_type("left"),
            policy_type("right"),
            max_steps=80,
            algorithm_seed=6,
        )
        calibrated_summary = calibrated.run()
        assert calibrated_summary.status.is_success


def test_single_agent_runner_supports_dfs_and_bfs_coverage_baselines():
    from experiments.single_agent_runner import run_single_agent_exploration

    grid_map = generate_empty_map(4, 4)
    for policy in (
        DepthFirstExplorationPolicy("left"),
        DepthFirstExplorationPolicy("right"),
        BreadthFirstExplorationPolicy("left"),
        BreadthFirstExplorationPolicy("right"),
    ):
        result = run_single_agent_exploration(
            grid_map, (1, 1), policy, max_steps=1000, seed=2026
        )
        assert result.completed
        assert result.coverage_ratio == 1.0
        assert result.unique_visited_cells == grid_map.free_cell_count


def test_reverse_distance_field_preserves_forward_bfs_tie_breaking():
    from collections import deque
    from types import SimpleNamespace

    from algorithms.directional_search import (
        ACTION_DELTAS,
        known_map_shortest_path,
        relative_action_order,
    )
    from simulation.records import CellState

    grid_map = generate_empty_map(5, 4)
    # Add a small obstacle pattern with multiple shortest routes.
    grid_map.grid[1, 2] = 1
    grid_map.grid[2, 2] = 1
    observation = SimpleNamespace(
        known_state=lambda p: (
            CellState.FREE if grid_map.is_free(p) else CellState.OBSTACLE
        ),
        known_map_version=0,
    )

    def reference_path(start, goal, heading, handedness):
        if start == goal:
            return [start]
        queue = deque([start])
        parent = {start: None}
        while queue:
            current = queue.popleft()
            for action in relative_action_order(heading, handedness):
                dx, dy = ACTION_DELTAS[action]
                neighbor = (current[0] + dx, current[1] + dy)
                if not grid_map.is_free(neighbor) or neighbor in parent:
                    continue
                parent[neighbor] = current
                if neighbor == goal:
                    path = [goal]
                    cursor = goal
                    while parent[cursor] is not None:
                        cursor = parent[cursor]
                        path.append(cursor)
                    return list(reversed(path))
                queue.append(neighbor)
        return None

    free_cells = grid_map.free_positions()
    for start in free_cells:
        for goal in free_cells:
            for heading in (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT):
                for handedness in ("left", "right"):
                    assert known_map_shortest_path(
                        observation, start, goal, heading, handedness
                    ) == reference_path(start, goal, heading, handedness)


def test_cut_dfs_can_execute_through_the_standard_single_agent_loop():
    from algorithms.cut_dfs import CutDFS
    grid_map = generate_empty_map(4, 4)
    agent, policy = _run_single_agent(CutDFS("left"), grid_map, (1, 1), max_steps=500)
    assert policy.is_complete
    assert policy._pruned_cells == {(1, 2), (2, 1), (2, 2)}
    assert agent.visited_cells.isdisjoint(policy._pruned_cells)
    assert agent.visited_cells | policy._pruned_cells == set(grid_map.free_positions())
