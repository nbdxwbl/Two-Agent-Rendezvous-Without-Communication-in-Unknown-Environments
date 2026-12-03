from types import SimpleNamespace

from tests.heading_helpers import with_heading

from algorithms.away import Away
from algorithms.cut_dfs import CutDFS
from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.directional_search import ACTION_DELTAS, turn_action
from simulation.records import Action, CellState, ObservationCell


def make_obs(
    heading=Action.UP,
    *,
    position=(0, 0),
    step=0,
    forward=CellState.FREE,
    left=CellState.FREE,
    right=CellState.FREE,
    back=CellState.FREE,
    extra=None,
    visited=(),
):
    dx, dy = ACTION_DELTAS[heading]
    la, ra = turn_action(heading, "left"), turn_action(heading, "right")
    ldx, ldy = ACTION_DELTAS[la]
    rdx, rdy = ACTION_DELTAS[ra]
    back_action = turn_action(turn_action(heading, "left"), "left")
    bdx, bdy = ACTION_DELTAS[back_action]
    px, py = position
    states = {
        position: CellState.FREE,
        (px + dx, py + dy): forward,
        (px + ldx, py + ldy): left,
        (px + rdx, py + rdy): right,
        (px + bdx, py + bdy): back,
    }
    # Supply the diagonal cells too, so ExploreEdge can distinguish open
    # space from a locally observed wall exactly as it does in real runs.
    for x in (-1, 1):
        for y in (-1, 1):
            states.setdefault((px + x, py + y), CellState.FREE)
    states.update(extra or {})
    visited_set = set(visited)
    return SimpleNamespace(
        step=step,
        position=position,
        known_state=states.get,
        known_cells=tuple(ObservationCell(p, s) for p, s in states.items()),
        known_free_cells=tuple(p for p, s in states.items() if s is CellState.FREE),
        known_map_version=len(states),
        visited_cells=tuple(visited_set),
        has_visited=lambda p: p in visited_set,
    )


def test_away_is_an_explore_edge_subclass_and_keeps_parent_navigation():
    assert issubclass(Away, ExploreEdge)
    assert Away._advance_route is ExploreEdge._advance_route
    assert Away._prepare_evacuation is ExploreEdge._prepare_evacuation
    assert Away._enclosed_components is ExploreEdge._enclosed_components
    assert Away._edge_action_from_current is ExploreEdge._edge_action_from_current
    assert Away._advance_to_edge_target is ExploreEdge._advance_to_edge_target
    assert Away._activate_edge_fallback is ExploreEdge._activate_edge_fallback
    assert Away._select_backtrack_action is CutDFS._select_backtrack_action


def test_detects_front_left_and_right_parallel_rows():
    obs = make_obs(Action.UP)
    policy = with_heading(Away("left"), "up")
    policy._physical_observation = obs
    policy._previous_known_region = {
        (0, -3),   # front lane
        (-1, -2),  # left lane
        (1, 0),    # right lane
    }

    assert policy._detect_rows(obs, (0, 0)) == {
        "front": 1,
        "left": 1,
        "right": 1,
    }


def test_three_row_detection_is_relative_to_all_four_headings():
    for heading in ACTION_DELTAS:
        fx, fy = ACTION_DELTAS[heading]
        left_action = turn_action(heading, "left")
        right_action = turn_action(heading, "right")
        lx, ly = ACTION_DELTAS[left_action]
        rx, ry = ACTION_DELTAS[right_action]
        policy = with_heading(Away("left"), heading)
        obs = make_obs(heading)
        policy._physical_observation = obs
        policy._previous_known_region = {
            (3 * fx, 3 * fy),
            (lx + 2 * fx, ly + 2 * fy),
            (rx, ry),
        }

        assert policy._detect_rows(obs, (0, 0)) == {
            "front": 1,
            "left": 1,
            "right": 1,
        }


def test_left_and_right_rows_include_explored_cells_behind_agent():
    """Side rows are full parallel lines, not only their forward halves."""
    for heading in ACTION_DELTAS:
        fx, fy = ACTION_DELTAS[heading]
        left_action = turn_action(heading, "left")
        right_action = turn_action(heading, "right")
        lx, ly = ACTION_DELTAS[left_action]
        rx, ry = ACTION_DELTAS[right_action]
        policy = with_heading(Away("left"), heading)
        obs = make_obs(heading)
        policy._physical_observation = obs
        # Both cells lie two steps behind the agent, on the complete side rows.
        policy._previous_known_region = {
            (lx - 2 * fx, ly - 2 * fy),
            (rx - 2 * fx, ry - 2 * fy),
        }

        assert policy._detect_rows(obs, (0, 0)) == {
            "front": 0,
            "left": 1,
            "right": 1,
        }


def test_agent_b_step_33_regression_prefers_straight_over_explored_left_row():
    """Reproduce random_medium_48 seed 2027 Agent-B's step-33 decision.

    Agent B was at (38, 34), facing up. Its old left row contained previously
    explored cells (37, 36) through (37, 39), while the forward ray was clear.
    The old forward-half-only scan missed those cells and let the left turn win.
    """
    obs = make_obs(Action.UP, right=CellState.OBSTACLE)
    policy = with_heading(Away("left"), "up")
    policy._physical_observation = obs
    policy._previous_known_region = {
        (-1, 2),  # world (37, 36) relative to current (38, 34)
        (-1, 3),  # world (37, 37)
        (-1, 4),  # world (37, 38)
        (-1, 5),  # world (37, 39)
    }
    candidates = [
        (Action.LEFT, (-1, 0)),
        (Action.UP, (0, -1)),
    ]

    assert policy._detect_rows(obs, (0, 0)) == {
        "front": 0,
        "left": 4,
        "right": 0,
    }
    assert policy._choose_frontier_candidate(obs, (0, 0), candidates) == candidates[1]


def test_unexplored_lane_candidate_outranks_explored_lane_candidate():
    obs = make_obs(Action.UP)
    policy = with_heading(Away("left"), "up")
    policy._physical_observation = obs
    # The front lane contains old explored cells; the left lane does not.
    policy._previous_known_region = {(0, -3)}
    candidates = [
        (Action.LEFT, (-1, 0)),
        (Action.UP, (0, -1)),
    ]

    assert policy._choose_frontier_candidate(obs, (0, 0), candidates) == candidates[0]
    assert policy._away_priority_overrides == 1


def test_agent_b_step_151_prefers_less_explored_map_right_row():
    """Reproduce seed-2026 Agent-B's wrong turn and require the lower-count row.

    At (40, 13), facing DOWN, relative-left is map RIGHT and contains four
    previously explored FREE cells. Relative-right is map LEFT and contains
    six. The forward cell is blocked, so the only legal local candidates are
    the two side rows. Away must choose map RIGHT (Action.RIGHT), even though
    ExploreEdge's left-hand wall alignment would choose map LEFT (Action.LEFT).
    """
    obs = make_obs(Action.DOWN, forward=CellState.OBSTACLE)
    policy = with_heading(Away("left"), "down")
    policy._physical_observation = obs
    policy._previous_known_region = {
        # Relative-left row: x=+1, four previously explored FREE cells.
        (1, -6), (1, -5), (1, -3), (1, -1),
        # Relative-right row: x=-1, six previously explored FREE cells.
        (-1, -8), (-1, -7), (-1, -6), (-1, -5), (-1, -3), (-1, -2),
    }
    candidates = [
        (Action.RIGHT, (1, 0)),  # relative-left / map right: 4 explored cells
        (Action.LEFT, (-1, 0)),  # relative-right / map left: 6 explored cells
    ]

    assert policy._detect_rows(obs, (0, 0)) == {
        "front": 0,
        "left": 4,
        "right": 6,
    }
    baseline = with_heading(ExploreEdge("left"), "down")
    baseline._physical_observation = obs
    assert baseline._choose_frontier_candidate(obs, (0, 0), candidates) == candidates[1]
    assert policy._choose_frontier_candidate(obs, (0, 0), candidates) == candidates[0]
    assert policy._away_priority_overrides == 1


def test_equal_row_priority_delegates_to_explore_edge():
    obs = make_obs(Action.UP)
    away = with_heading(Away("left"), "up")
    baseline = with_heading(ExploreEdge("left"), "up")
    away._physical_observation = baseline._physical_observation = obs
    candidates = [
        (Action.LEFT, (-1, 0)),
        (Action.UP, (0, -1)),
        (Action.RIGHT, (1, 0)),
    ]

    assert away._choose_frontier_candidate(obs, (0, 0), candidates) == (
        baseline._choose_frontier_candidate(obs, (0, 0), candidates)
    )
    assert away._choose_frontier_candidate(obs, (0, 0), candidates)[0] is Action.UP


def test_when_all_candidate_rows_are_explored_parent_policy_breaks_tie():
    obs = make_obs(Action.UP, forward=CellState.OBSTACLE)
    away = with_heading(Away("left"), "up")
    baseline = with_heading(ExploreEdge("left"), "up")
    away._physical_observation = baseline._physical_observation = obs
    explored = {(0, -2), (-1, -2), (1, -2)}
    away._previous_known_region = set(explored)
    baseline._previous_known_region = set(explored)
    candidates = [
        (Action.LEFT, (-1, 0)),
        (Action.RIGHT, (1, 0)),
    ]

    assert away._choose_frontier_candidate(obs, (0, 0), candidates) == (
        baseline._choose_frontier_candidate(obs, (0, 0), candidates)
    )


def test_two_clear_side_lanes_use_explore_edge_tie_breaking():
    obs = make_obs(Action.UP)
    away = with_heading(Away("right"), "up")
    baseline = with_heading(ExploreEdge("right"), "up")
    away._physical_observation = baseline._physical_observation = obs
    # Front is explored, while left and right are equally unexplored.
    explored = {(0, -3)}
    away._previous_known_region = set(explored)
    baseline._previous_known_region = set(explored)
    candidates = [
        (Action.LEFT, (-1, 0)),
        (Action.UP, (0, -1)),
        (Action.RIGHT, (1, 0)),
    ]
    preferred_subset = [candidates[0], candidates[2]]

    assert away._choose_frontier_candidate(obs, (0, 0), candidates) == (
        baseline._choose_frontier_candidate(obs, (0, 0), preferred_subset)
    )


def test_initial_straight_yields_to_a_legal_unexplored_side_lane():
    obs = make_obs(Action.UP)
    policy = with_heading(Away("left"), "up")
    policy._physical_observation = obs
    policy._previous_known_region = {(0, -3)}

    assert policy._allow_initial_straight(obs, (0, 0), (0, -1)) is False
    assert policy._away_initial_straight_overrides == 1


def test_initial_straight_yields_to_side_with_fewer_nonzero_explored_cells():
    obs = make_obs(Action.UP)
    policy = with_heading(Away("left"), "up")
    policy._physical_observation = obs
    # Front has 2 explored cells, left has 1, and right has 2.
    policy._previous_known_region = {
        (0, -2), (0, -3),
        (-1, -2),
        (1, -2), (1, -3),
    }

    assert policy._detect_rows(obs, (0, 0)) == {
        "front": 2, "left": 1, "right": 2,
    }
    assert policy._allow_initial_straight(obs, (0, 0), (0, -1)) is False
    assert policy._away_initial_straight_overrides == 1


def test_initial_straight_is_preserved_when_lane_priorities_are_equal():
    obs = make_obs(Action.UP)
    away = with_heading(Away("left"), "up")
    baseline = with_heading(ExploreEdge("left"), "up")
    away._physical_observation = baseline._physical_observation = obs

    assert away._allow_initial_straight(obs, (0, 0), (0, -1)) == (
        baseline._allow_initial_straight(obs, (0, 0), (0, -1))
    )


def test_initial_wall_alignment_yields_to_the_other_clear_side_lane():
    obs = make_obs(Action.UP, forward=CellState.OBSTACLE)
    policy = with_heading(Away("right"), "up")  # right hand defaults to a left alignment turn
    policy._physical_observation = obs
    policy._previous_known_region = {(-1, -3)}  # left lane explored; right is clear

    assert policy._allow_initial_alignment(obs, (0, 0), (-1, 0)) is False
    assert policy._away_initial_alignment_overrides == 1


def test_initial_alignment_yields_to_side_with_fewer_nonzero_explored_cells():
    obs = make_obs(Action.UP, forward=CellState.OBSTACLE)
    policy = with_heading(Away("right"), "up")
    policy._physical_observation = obs
    # The default alignment is relative-left (2 old cells); relative-right has 1.
    policy._previous_known_region = {
        (-1, -2), (-1, -3),
        (1, -2),
    }

    assert policy._detect_rows(obs, (0, 0)) == {
        "front": 0, "left": 2, "right": 1,
    }
    assert policy._allow_initial_alignment(obs, (0, 0), (-1, 0)) is False
    assert policy._away_initial_alignment_overrides == 1


def test_corner_uses_the_other_legal_turn_when_preferred_side_is_blocked():
    obs = make_obs(
        Action.UP,
        forward=CellState.OBSTACLE,
        left=CellState.OBSTACLE,
        right=CellState.FREE,
    )
    policy = with_heading(Away("right"), "up")
    policy._physical_observation = obs
    candidate = (Action.RIGHT, (1, 0))

    assert policy._choose_frontier_candidate(obs, (0, 0), [candidate]) == candidate


def test_dead_end_uses_inherited_shortest_known_map_backtracking():
    states = {
        (0, -1): CellState.FREE,
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,  # pending branch at the parent
    }
    visited = {(0, -1), (0, 0)}
    obs = SimpleNamespace(
        position=(0, -1),
        known_state=states.get,
        known_cells=tuple(ObservationCell(p, s) for p, s in states.items()),
        known_free_cells=tuple(states),
        known_map_version=1,
        visited_cells=tuple(visited),
        has_visited=lambda p: p in visited,
    )
    policy = with_heading(Away("left"), "up")
    policy._physical_observation = obs
    policy._stack = [(0, 0), (0, -1)]
    policy._discovered = {(0, 0), (0, -1)}
    policy._parent = {(0, 0): None, (0, -1): (0, 0)}

    assert policy._select_backtrack_action(obs, (0, -1)) is Action.DOWN
    assert policy._route_target == (0, 0)


def test_backward_candidate_is_not_removed_by_row_filter():
    obs = make_obs(Action.UP, forward=CellState.OBSTACLE,
                   left=CellState.OBSTACLE, right=CellState.OBSTACLE)
    policy = with_heading(Away("left"), "up")
    policy._physical_observation = obs
    backward = (Action.DOWN, (0, 1))

    assert policy._choose_frontier_candidate(obs, (0, 0), [backward]) == backward


def test_detection_runs_once_for_each_non_fallback_decision(monkeypatch):
    obs = make_obs(Action.UP)
    policy = with_heading(Away("left"), "up")
    calls = []
    original_detect = policy._detect_rows

    def counted_detect(observation, current):
        calls.append((current, policy._heading))
        return original_detect(observation, current)

    monkeypatch.setattr(policy, "_detect_rows", counted_detect)
    def local_exploration_decision(self, observation):
        self._current_row_states(observation, observation.position)
        return Action.UP

    monkeypatch.setattr(Edge, "select_action", local_exploration_decision)

    assert policy.select_action(obs) is Action.UP
    assert policy.select_action(obs) is Action.UP
    assert len(calls) == 2
    assert policy._away_detection_steps == 2


def test_reserved_bfs_backtrack_skips_away_and_resumes_at_branchpoint(monkeypatch):
    """BFS transit is not an Away decision; the target branchpoint is."""
    policy = with_heading(Away("left"), "right")
    policy._wall_contacted = True
    policy._update_pruning = lambda observation: False

    transit_obs = make_obs(
        Action.RIGHT,
        position=(0, 0),
        extra={(1, 0): CellState.FREE, (2, 0): CellState.FREE},
        visited={(0, 0)},
    )
    policy._route_target = (2, 0)
    policy._route_kind = "stack"
    policy._route_path = [(0, 0), (1, 0), (2, 0)]
    policy._route_map_version = transit_obs.known_map_version

    calls = []
    original_detect = policy._detect_rows

    def counted_detect(observation, current):
        calls.append((observation.step, current))
        return original_detect(observation, current)

    monkeypatch.setattr(policy, "_detect_rows", counted_detect)
    assert policy.select_action(transit_obs) is Action.RIGHT
    assert calls == []
    assert policy._away_detection_steps == 0

    # On arrival, the inherited route manager clears the route and immediately
    # falls through to the pending branch's local DFS decision. Away scans then.
    branch_obs = make_obs(
        Action.RIGHT,
        position=(2, 0),
        step=1,
        extra={(3, 0): CellState.FREE},
        visited={(0, 0), (2, 0)},
    )
    policy._route_path = [(0, 0), (1, 0), (2, 0)]
    policy._route_map_version = branch_obs.known_map_version
    policy._stack = [(0, 0), (2, 0)]
    policy._parent = {(0, 0): None, (2, 0): (0, 0)}
    policy._discovered = {(0, 0), (2, 0)}
    assert policy.select_action(branch_obs) is not Action.WAIT
    assert len(calls) == 1
    assert policy._away_detection_steps == 1


def test_edge_fallback_does_not_run_away_detection(monkeypatch):
    obs = make_obs(Action.UP)
    policy = with_heading(Away("left"), "up")
    policy._edge_active = True
    policy._edge_stalled = True

    def unexpected_detection(*args, **kwargs):
        raise AssertionError("Away detection must be disabled during Edge fallback")

    monkeypatch.setattr(policy, "_detect_rows", unexpected_detection)
    assert policy.select_action(obs) is Action.WAIT
    assert policy._away_detection_steps == 0
    assert policy._away_last_row_states is None


def test_config_describes_new_row_priority_and_inherited_fallback():
    config = Away().get_config()
    assert config["version"] == "3.3"
    assert "every_local_exploration_decision" in config["row_detection"]
    assert "complete_left_and_right_parallel_rows" in config["row_detection"]
    assert "fewer_explored_free_cells_outranks_more" in config["row_priority"]
    assert "skip_reserved_bfs_routes" in config["row_detection"]
    assert "resumed_at_target_branchpoint" in config["bfs_navigation_detection"]
    assert config["backtracking"] == "inherited_cut_dfs_shortest_known_map_backtracking"
    assert config["fallback_detection"] == "disabled_after_edge_fallback_activation"
    assert "weighted" not in config["backtracking"]
