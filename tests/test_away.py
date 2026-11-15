from types import SimpleNamespace
import json
from pathlib import Path

import numpy as np
import pytest

from algorithms.away import Away
from algorithms.cut_dfs import CutDFS
from algorithms.directional_search import ACTION_DELTAS, turn_action
from algorithms.explore_edge import ExploreEdge
from maps.grid_map import GridMap
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.records import Action, CellState, ObservationCell


def observation(normal, left_extra=0, right_extra=0, position=(0, 0)):
    x, y = position
    nx, ny = ACTION_DELTAS[normal]
    lx, ly = ACTION_DELTAS[turn_action(normal, "left")]
    states = {
        (x, y): CellState.FREE,
        (x + nx, y + ny): CellState.OBSTACLE,
        (x + lx, y + ly): CellState.FREE,
        (x - lx, y - ly): CellState.FREE,
    }
    for sign, count in ((1, left_extra), (-1, right_extra)):
        for i in range(2, count + 2):
            states[(x + sign * i * lx, y + sign * i * ly)] = CellState.FREE
    return SimpleNamespace(
        position=position,
        known_cells=tuple(ObservationCell(p, s) for p, s in states.items()),
        known_state=states.get,
        known_free_cells=tuple(p for p, s in states.items() if s is CellState.FREE),
        visited_cells=(position,),
        has_visited=lambda p: p == position,
        known_map_version=len(states),
    )


@pytest.mark.parametrize("normal", list(ACTION_DELTAS))
@pytest.mark.parametrize("hand", ["left", "right"])
@pytest.mark.parametrize("less", ["left", "right"])
def test_front_wall_picks_less_explored_legal_side(normal, hand, less):
    obs = observation(
        normal,
        0 if less == "left" else 4,
        0 if less == "right" else 4,
    )
    policy = Away(hand, normal)
    action = policy.select_action(obs)
    assert action is turn_action(normal, less)
    assert policy.handedness == hand
    assert policy._away_checks == 1
    assert policy._pending == (obs.position, ACTION_DELTAS[action], "descend")


@pytest.mark.parametrize("normal", list(ACTION_DELTAS))
@pytest.mark.parametrize("hand", ["left", "right"])
def test_equal_counts_keep_exact_explore_edge_default_turn(normal, hand):
    obs = observation(normal, 3, 3)
    away = Away(hand, normal)
    baseline = ExploreEdge(hand, normal)
    assert away.select_action(obs) == baseline.select_action(obs)
    assert away._away_ties == 1


def test_counts_all_observed_free_cells_but_excludes_line_walls_and_unknown():
    policy = Away()
    obs = observation(Action.UP, 3, 0)
    states = {cell.position: cell.state for cell in obs.known_cells}
    states[(0, -10)] = CellState.FREE  # on the dividing line, excluded
    states[(15, 5)] = CellState.OBSTACLE
    states[(-15, 5)] = CellState.UNKNOWN
    obs.known_cells = tuple(ObservationCell(k, v) for k, v in states.items())
    policy._physical_observation = obs
    policy._pruned_cells = {(-15, 5)}
    assert policy._half_plane_counts(obs, (0, 0), Action.UP) == (4, 1)


def test_side_wall_does_not_trigger_away_and_forward_candidate_goes_straight():
    policy = Away("left", "up")
    states = {
        (0, 0): CellState.FREE,
        (0, -1): CellState.FREE,
        (-1, 0): CellState.FREE,
        (1, 0): CellState.OBSTACLE,
    }
    obs = SimpleNamespace(
        position=(0, 0),
        known_state=states.get,
        known_cells=tuple(ObservationCell(p, s) for p, s in states.items()),
        known_map_version=1,
    )
    policy._physical_observation = obs
    candidates = [
        (Action.LEFT, (-1, 0)),
        (Action.UP, (0, -1)),
    ]
    assert policy._choose_frontier_candidate(obs, obs.position, candidates) == candidates[1]
    assert policy._away_checks == 0


def test_each_new_front_wall_is_judged_independently_without_wall_hand_latch():
    policy = Away("left", "up")
    first = observation(Action.UP, 0, 5)
    policy._physical_observation = first
    assert policy._choose_frontier_candidate(
        first,
        first.position,
        [(Action.LEFT, (-1, 0)), (Action.RIGHT, (1, 0))],
    )[0] is Action.LEFT
    assert not hasattr(policy, "_away_hand")
    assert not hasattr(policy, "_away_normal")

    # After turning, the old wall is now beside the agent. With a clear
    # forward cell, the next decision continues straight rather than following
    # the previous wall side.
    policy._heading = Action.LEFT
    second_states = {
        (-1, 0): CellState.FREE,
        (-2, 0): CellState.FREE,
        (-1, -1): CellState.OBSTACLE,
        (-1, 1): CellState.FREE,
    }
    second = SimpleNamespace(
        position=(-1, 0),
        known_state=second_states.get,
        known_cells=tuple(ObservationCell(p, s) for p, s in second_states.items()),
        known_map_version=2,
    )
    policy._physical_observation = second
    candidates = [(Action.UP, (-1, -1)), (Action.LEFT, (-2, 0))]
    assert policy._choose_frontier_candidate(second, second.position, candidates) == candidates[1]
    assert policy._away_checks == 1


def test_preferred_but_unavailable_tangent_uses_only_legal_alternative():
    policy = Away("left", "up")
    obs = observation(Action.UP, 0, 5)
    policy._physical_observation = obs
    only_legal = (Action.RIGHT, (1, 0))
    assert policy._choose_frontier_candidate(obs, (0, 0), [only_legal]) == only_legal
    assert policy._away_checks == 0
    assert policy._away_forced_turns == 1


def test_no_tangent_keeps_parent_candidate_fallback():
    policy = Away("left", "up")
    obs = observation(Action.UP, 0, 5)
    policy._physical_observation = obs
    backward = (Action.DOWN, (0, 1))
    assert policy._choose_frontier_candidate(obs, (0, 0), [backward]) == backward
    assert policy._away_no_tangent_fallbacks == 1


def test_no_wall_straight_behavior_matches_explore_edge_in_open_space():
    env = Environment(GridMap(np.zeros((7, 7), dtype=int)))
    agent = Agent("A", (3, 3))
    agent.update_observation(env.observe(agent.position, observer_id="A", step=0))
    obs = agent.decision_view(0)
    away = Away("right", "down")
    baseline = ExploreEdge("right", "down")
    assert away.select_action(obs) == baseline.select_action(obs)
    assert away._away_checks == 0


def test_fallback_disables_away_judgment_and_inherits_edge_cruise(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    states = {(x, y): CellState.FREE for x in range(4) for y in range(4)}
    away = Away("left", "up")
    baseline = ExploreEdge("left", "up")

    def forbidden(*args):
        raise AssertionError("half-plane comparison must not run in edge fallback")

    away._half_plane_counts = forbidden
    position = (0, 0)
    for _ in range(24):
        obs = SimpleNamespace(
            position=position,
            known_cells=tuple(ObservationCell(k, v) for k, v in states.items()),
            known_state=states.get,
            known_map_version=1,
        )
        action = away.select_action(obs)
        baseline_action = baseline.select_action(obs)
        assert action == baseline_action
        dx, dy = ACTION_DELTAS[action]
        position = (position[0] + dx, position[1] + dy)
    assert away._edge_active
    assert away.handedness == "left"


def test_config_reports_front_wall_trigger_and_no_physical_wall_following():
    config = Away().get_config()
    assert config["version"] == "1.2"
    assert "forward_cell_is_obstacle" in config["away_rule"]
    assert config["wall_following"] == "disabled_physical_wall_following"
    assert config["local_tie_break_order"].startswith("front_physical_wall_away_half_plane_choice")
    assert config["away_fallback"].startswith("inherited_edge_perimeter_cruise")


def test_navigation_pruning_and_perimeter_methods_are_inherited_unchanged():
    for name in (
        "_advance_route",
        "_prepare_evacuation",
        "_enclosed_components",
        "_edge_action_from_current",
        "_advance_to_edge_target",
        "_activate_edge_fallback",
    ):
        assert getattr(Away, name) is getattr(ExploreEdge, name)


def test_registration_and_configs():
    from algorithms.names import (
        algorithm_result_label,
        canonical_algorithm_name,
        handedness_from_alias,
    )
    from examples.run_experiment import _make_policy
    from experiments.experiment_config import ExperimentConfig
    from tools.batch_experiment_manager import expand_cases, load_json

    assert canonical_algorithm_name("away_left") == "away"
    assert handedness_from_alias("away_right") == "right"
    assert algorithm_result_label("away", "left") == "away_L"
    assert isinstance(_make_policy({"name": "away_right"}), Away)
    for path in Path("configs/experiments").glob("away_*.json"):
        ExperimentConfig.load(path)
    batch = load_json(Path("configs/batches/away_comparison.json"))
    cases = expand_cases(batch, load_json(Path(batch["base_config"])))
    assert len(cases) == 12
    bad = json.loads(Path("configs/experiments/away_dual_left_right.json").read_text())
    bad["algorithms"]["agent_a"]["handedness"] = "bad"
    with pytest.raises(ValueError):
        ExperimentConfig._validate(bad)


@pytest.mark.parametrize("normal", list(ACTION_DELTAS))
@pytest.mark.parametrize("side", ["left", "right"])
def test_corner_uses_only_legal_side_without_counting(normal, side):
    policy = Away("left", normal)
    obs = observation(normal, 0, 0)
    action = turn_action(normal, side)
    target = ACTION_DELTAS[action]

    def forbidden(*args):
        raise AssertionError("one legal side needs no comparison")

    policy._half_plane_counts = forbidden
    policy._physical_observation = obs
    assert policy._choose_frontier_candidate(
        obs, (0, 0), [(action, target)]
    ) == (action, target)
    assert policy._away_forced_turns == 1


def test_dead_end_uses_cutdfs_shortest_route_through_visited_pruned_free_cells():
    policy = Away("left", "up")
    policy._wall_contacted = True
    policy._explored_boundary_following = True
    free = {(0, 0), (0, 1), (0, 2), (1, 2)}
    states = {
        q: CellState.OBSTACLE
        for x, y in free
        for q in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y))
    }
    states.update({q: CellState.FREE for q in free})
    visited = {(0, 0), (0, 1), (0, 2)}
    raw = SimpleNamespace(
        position=(0, 0),
        known_state=states.get,
        known_cells=tuple(ObservationCell(q, s) for q, s in states.items()),
        known_free_cells=tuple(free),
        has_visited=lambda q: q in visited,
        known_map_version=len(states),
        visited_cells=tuple(visited),
    )
    policy._stack = [(0, 2), (0, 1), (0, 0)]
    policy._discovered = set(visited)
    policy._pruned_cells = {(0, 1)}
    policy._physical_observation = raw
    from algorithms.cut_dfs import _PrunedObservationView

    action = policy._select_backtrack_action(
        _PrunedObservationView(raw, policy._pruned_cells), (0, 0)
    )
    assert action is Action.DOWN
    assert policy._route_path == [(0, 0), (0, 1), (0, 2)]
    assert not policy._explored_boundary_following
    assert states[policy._route_path[1]] is CellState.FREE


def test_dead_end_full_sensor_flow_backtracks_instead_of_waiting():
    from simulation.movement import resolve_action

    env = Environment(
        GridMap(np.array([[1, 1, 1, 1, 1], [1, 0, 0, 0, 1], [1, 1, 1, 1, 1]]))
    )
    agent = Agent("A", (1, 1))
    policy = Away("left", "right")
    actions = []
    positions = [agent.position]
    for step in range(5):
        agent.update_observation(
            env.observe(agent.position, observer_id="A", step=step)
        )
        action = policy.select_action(agent.decision_view(step))
        actions.append(action)
        result = resolve_action(env, "A", agent.position, action)
        agent.apply_action_result(result)
        positions.append(agent.position)

    assert positions[:4] == [(1, 1), (2, 1), (3, 1), (2, 1)]
    assert actions[2] is Action.LEFT
    assert Action.WAIT not in actions
