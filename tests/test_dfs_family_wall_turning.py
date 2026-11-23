"""Shared wall-aware turning contract for the left/right DFS family."""
from __future__ import annotations

import numpy as np
import pytest

from algorithms.dfs import DepthFirstExplorationPolicy
from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS
from algorithms.cut_dfs import CutDFS
from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.away import Away
from algorithms.directional_search import ACTION_DELTAS, turn_action
from maps.grid_map import GridMap
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.records import Action
from tests.heading_helpers import with_heading


DFS_FAMILY = (
    DepthFirstExplorationPolicy,
    ShortestBacktrackingDFS,
    CutDFS,
    Edge,
    ExploreEdge,
    Away,
)


def _observe(grid: np.ndarray, position=(1, 1), step=0):
    env = Environment(GridMap(grid))
    agent = Agent("A", position)
    agent.update_observation(env.observe(position, observer_id="A", step=step))
    return env, agent, agent.decision_view(step)


def _all_walls(size=3):
    return np.ones((size, size), dtype=np.uint8)


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness, expected", [("left", Action.RIGHT), ("right", Action.LEFT)])
def test_front_wall_uses_only_legal_lateral_turn_when_alignment_side_is_blocked(
    policy_type, handedness, expected
):
    # Front wall + preferred wall-hand side wall + only the opposite lateral
    # cell free. Every DFS-family policy must take the available turn.
    grid = _all_walls()
    grid[1, 1] = 0
    grid[1, 0] = 1 if handedness == "left" else 0  # left of center
    grid[1, 2] = 0 if handedness == "left" else 1  # right of center
    grid[0, 1] = 1  # front blocked
    grid[2, 1] = 1  # rear blocked
    _, _, observation = _observe(grid)

    policy = with_heading(policy_type(handedness=handedness), "up")
    action = policy.select_action(observation)
    assert action is expected, (policy_type.__name__, handedness, action)
    assert action is not Action.WAIT


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness, expected", [("left", Action.DOWN), ("right", Action.DOWN)])
def test_front_wall_dead_end_uses_backward_frontier_if_no_lateral_exit(
    policy_type, handedness, expected
):
    # Both side cells and the forward cell are walls; the backward cell is
    # the only known-FREE, unvisited exit. This is a root-state corner, so the
    # backward cell must be explored rather than returning WAIT.
    grid = _all_walls()
    grid[1, 1] = 0
    grid[2, 1] = 0
    _, _, observation = _observe(grid)

    policy = with_heading(policy_type(handedness=handedness), "up")
    action = policy.select_action(observation)
    assert action is expected, (policy_type.__name__, handedness, action)
    assert action is not Action.WAIT


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness", ["left", "right"])
def test_hand_side_wall_does_not_force_turn_when_forward_is_open(policy_type, handedness):
    # Keep the preferred hand-side wall and the opposite-side wall present.
    # The forward cell is open, so the wall-contact decision must continue
    # straight rather than turning merely because a lateral wall was sensed.
    grid = _all_walls()
    grid[1, 1] = 0
    grid[0, 1] = 0
    _, _, observation = _observe(grid)

    policy = with_heading(policy_type(handedness=handedness), "up")
    action = policy.select_action(observation)
    assert action is Action.UP, (policy_type.__name__, handedness, action)


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness", ["left", "right"])
def test_opposite_side_wall_alone_does_not_interrupt_initial_straight_motion(
    policy_type, handedness
):
    grid = np.zeros((5, 5), dtype=np.uint8)
    # Heading UP: x=3 is the opposite (right) side for left-hand, x=1 is
    # the opposite (left) side for right-hand.
    opposite_x = 3 if handedness == "left" else 1
    grid[2, opposite_x] = 1
    _, _, observation = _observe(grid, position=(2, 2))

    policy = with_heading(policy_type(handedness=handedness), "up")
    assert policy.select_action(observation) is Action.UP
    assert not policy.wall_contacted


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness", ["left", "right"])
def test_opposite_half_plane_diagonal_wall_does_not_interrupt_initial_straight_motion(
    policy_type, handedness
):
    grid = np.zeros((5, 5), dtype=np.uint8)
    # Heading UP. One forward-opposite diagonal is sufficient to test that
    # the shared DFS wall-alignment helper does not react to diagonal walls.
    opposite_x = 3 if handedness == "left" else 1
    grid[1, opposite_x] = 1
    _, _, observation = _observe(grid, position=(2, 2))

    policy = with_heading(policy_type(handedness=handedness), "up")
    assert policy.select_action(observation) is Action.UP
    assert not policy.wall_contacted


def test_bfs_is_not_modified_by_dfs_family_wall_turning_update():
    # This update intentionally targets DFS-derived policies only.
    from algorithms.bfs import BreadthFirstExplorationPolicy

    policy = with_heading(BreadthFirstExplorationPolicy(handedness="left"), "up")
    assert policy.get_config()["version"] == "1.0"


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness, expected", [("left", Action.RIGHT), ("right", Action.LEFT)])
def test_front_wall_keeps_existing_hand_alignment_when_that_turn_is_legal(
    policy_type, handedness, expected
):
    # With the preferred hand-side cell and the alignment cell both open,
    # the front wall should still be rounded in the inherited hand-following
    # direction. The safe-turn fallback must not replace a legal alignment.
    grid = _all_walls()
    grid[1, 1] = 0
    grid[0, 1] = 1  # front wall
    grid[2, 1] = 1  # rear wall
    grid[1, 0] = 0  # left side
    grid[1, 2] = 0  # right side
    _, _, observation = _observe(grid)

    policy = with_heading(policy_type(handedness=handedness), "up")
    assert policy.select_action(observation) is expected


def test_all_dfs_family_versions_expose_the_shared_safe_turn_rule():
    expected_versions = {
        DepthFirstExplorationPolicy: "1.1",
        ShortestBacktrackingDFS: "1.0",
        CutDFS: "1.3",
        Edge: "1.3",
        ExploreEdge: "2.4",
        Away: "3.3",  # Retired policy: asserted only for compatibility, not modified.
    }
    for policy_type, version in expected_versions.items():
        config = policy_type().get_config()
        assert config["version"] == version
        assert "initial_motion" in config
        assert "wall_following" in config


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness", ["left", "right"])
@pytest.mark.parametrize("heading", list(ACTION_DELTAS))
def test_corner_turn_fallback_is_heading_relative_for_entire_dfs_family(
    policy_type, handedness, heading
):
    # Rotate the same corner geometry through all four absolute headings.
    center = (2, 2)
    grid = _all_walls(5)
    grid[center[1], center[0]] = 0

    def set_relative(action, value):
        dx, dy = ACTION_DELTAS[action]
        x, y = center[0] + dx, center[1] + dy
        grid[y, x] = value

    hand_action = turn_action(heading, "left" if handedness == "left" else "right")
    opposite_action = turn_action(heading, "right" if handedness == "left" else "left")
    set_relative(heading, 1)          # front wall
    set_relative(hand_action, 1)      # configured hand side blocked
    set_relative(opposite_action, 0)  # only legal lateral turn
    back_action = turn_action(turn_action(heading, "left"), "left")
    set_relative(back_action, 1)

    _, _, observation = _observe(grid, position=center)
    policy = with_heading(policy_type(handedness=handedness), heading.value)
    assert policy.select_action(observation) is opposite_action


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness", ["left", "right"])
@pytest.mark.parametrize("heading", list(ACTION_DELTAS))
def test_backward_frontier_is_used_when_both_turns_and_front_are_blocked(
    policy_type, handedness, heading
):
    center = (2, 2)
    grid = _all_walls(5)
    grid[center[1], center[0]] = 0
    back_action = turn_action(turn_action(heading, "left"), "left")
    dx, dy = ACTION_DELTAS[back_action]
    grid[center[1] + dy, center[0] + dx] = 0
    _, _, observation = _observe(grid, position=center)

    policy = with_heading(policy_type(handedness=handedness), heading.value)
    assert policy.select_action(observation) is back_action


@pytest.mark.parametrize("policy_type", DFS_FAMILY)
@pytest.mark.parametrize("handedness", ["left", "right"])
@pytest.mark.parametrize("heading", list(ACTION_DELTAS))
def test_no_new_local_turn_uses_inherited_backtracking_to_pending_parent_branch(
    policy_type, handedness, heading
):
    from types import SimpleNamespace
    from simulation.records import CellState, ObservationCell

    current = (2, 2)
    back_action = turn_action(turn_action(heading, "left"), "left")
    back_dx, back_dy = ACTION_DELTAS[back_action]
    parent = (current[0] + back_dx, current[1] + back_dy)
    branch_action = turn_action(back_action, "left")
    branch_dx, branch_dy = ACTION_DELTAS[branch_action]
    pending_branch = (parent[0] + branch_dx, parent[1] + branch_dy)

    states = {
        current: CellState.FREE,
        parent: CellState.FREE,
        pending_branch: CellState.FREE,
    }
    for action in (heading, turn_action(heading, "left"), turn_action(heading, "right")):
        dx, dy = ACTION_DELTAS[action]
        states[(current[0] + dx, current[1] + dy)] = CellState.OBSTACLE

    visited = {current, parent}
    observation = SimpleNamespace(
        position=current,
        known_state=states.get,
        known_cells=tuple(ObservationCell(p, state) for p, state in states.items()),
        known_free_cells=tuple(p for p, state in states.items() if state is CellState.FREE),
        known_map_version=1,
        visited_cells=tuple(visited),
        has_visited=lambda p: p in visited,
    )

    policy = with_heading(policy_type(handedness=handedness), heading.value)
    policy._physical_observation = observation
    policy._wall_contacted = True
    policy._stack = [parent, current]
    policy._parent = {parent: None, current: parent}
    policy._discovered = {parent, current}

    action = policy._select_backtrack_action(observation, current)
    assert action is back_action, (policy_type.__name__, handedness, heading, action)
