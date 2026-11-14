from types import SimpleNamespace

from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.names import (
    algorithm_result_label,
    canonical_algorithm_name,
    handedness_from_alias,
    supported_algorithm_names,
)
from examples.run_experiment import _make_policy
from experiments.experiment_config import ExperimentConfig
from simulation.records import Action, CellState, SimulationStatus


def _observation(states, *, position=(0, 0), visited=()):
    visited_set = set(visited)
    return SimpleNamespace(
        position=position,
        known_state=lambda p: states.get(p),
        has_visited=lambda p: p in visited_set,
        visited_cells=tuple(visited_set),
        known_map_version=1,
    )


def _free_neighborhood(center=(0, 0)):
    x, y = center
    return {
        (x + dx, y + dy): CellState.FREE
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        if (dx, dy) != (0, 0)
    } | {center: CellState.FREE}


def test_explore_edge_is_a_separate_registered_policy():
    assert canonical_algorithm_name("explore_edge_left") == "explore_edge"
    assert canonical_algorithm_name("explore_edge_right") == "explore_edge"
    assert handedness_from_alias("explore_edge_right") == "right"
    assert algorithm_result_label("explore_edge", "left") == "explore_edge_L"
    assert "explore_edge" in supported_algorithm_names()
    policy = _make_policy({"name": "explore_edge_right", "initial_heading": "up"})
    assert isinstance(policy, ExploreEdge)
    assert isinstance(policy, Edge)
    assert policy.handedness == "right"


def test_explore_edge_example_profile_passes_config_validation():
    config = ExperimentConfig.load(
        "configs/experiments/explore_edge_dual_left_right.json"
    )
    assert config.data["algorithms"]["agent_a"]["name"] == "explore_edge"
    assert config.data["algorithms"]["agent_b"]["name"] == "explore_edge"


def test_open_space_keeps_heading_without_comparing_visibility_gain():
    states = _free_neighborhood()
    observation = _observation(states, visited=((0, 1),))
    policy = ExploreEdge(handedness="left", initial_heading="up")
    policy._physical_observation = observation
    candidates = [
        (Action.LEFT, (-1, 0)),
        (Action.UP, (0, -1)),
        (Action.RIGHT, (1, 0)),
    ]
    assert policy._is_open_straight_approach(observation, (0, 0))
    assert policy._choose_frontier_candidate(observation, (0, 0), candidates) == candidates[1]
    assert not hasattr(policy, "_visible_gain")
    assert not hasattr(policy, "_max_local_gain")


def test_known_diagonal_wall_ends_open_space_and_restores_edge_priority():
    # Regression from the uploaded rooms_16_48 run: after B's 41st move it is
    # at (27, 33), heading RIGHT. All four cardinal neighbors are FREE, but
    # (26, 32) is a previously observed diagonal wall. This is not open space;
    # the original left-handed L-F-R order must choose UP.
    current = (27, 33)
    states = _free_neighborhood(current)
    states[(26, 32)] = CellState.OBSTACLE
    observation = _observation(
        states,
        position=current,
        visited=((26, 33), current),
    )
    policy = ExploreEdge(handedness="left", initial_heading="right")
    policy._physical_observation = observation
    candidates = [
        (Action.UP, (27, 32)),
        (Action.RIGHT, (28, 33)),
        (Action.DOWN, (27, 34)),
    ]
    assert all(
        observation.known_state(position) is CellState.FREE
        for position in ((27, 32), (28, 33), (27, 34), (26, 33))
    )
    assert not policy._is_open_straight_approach(observation, current)
    assert policy._choose_frontier_candidate(observation, current, candidates) == candidates[0]


def test_explored_area_boundary_uses_previous_known_free_footprint_not_route():
    states = _free_neighborhood()
    observation = _observation(states)
    policy = ExploreEdge(handedness="right", initial_heading="right")
    policy._physical_observation = observation
    # These are previously observed FREE cells, not necessarily visited cells.
    # Forward (1, 0) is in the old explored area. Moving UP keeps that area on
    # the right-hand side at (1, -1), while DOWN/LEFT do not.
    policy._previous_known_region = {(1, 0), (1, -1)}
    candidates = [
        (Action.DOWN, (0, 1)),
        (Action.UP, (0, -1)),
        (Action.LEFT, (-1, 0)),
    ]
    assert policy._choose_frontier_candidate(observation, (0, 0), candidates) == candidates[1]
    assert policy._explored_boundary_following


def test_side_or_diagonal_old_route_contact_does_not_stop_open_straight_motion():
    states = _free_neighborhood()
    observation = _observation(states)
    policy = ExploreEdge(handedness="right", initial_heading="up")
    policy._physical_observation = observation
    # The old explored footprint is beside/diagonal to the current cell, but
    # the forward cell remains new and no wall is known nearby. Rule 1 must
    # continue straight rather than turning early to trace the old route.
    policy._previous_known_region = {(1, 0), (-1, 1), (0, 1)}
    candidates = [
        (Action.RIGHT, (1, 0)),
        (Action.UP, (0, -1)),
        (Action.LEFT, (-1, 0)),
    ]
    assert policy._is_open_straight_approach(observation, (0, 0))
    assert policy._choose_frontier_candidate(observation, (0, 0), candidates) == candidates[1]


def test_forward_old_area_stops_open_straight_and_enters_boundary_mode():
    states = _free_neighborhood()
    observation = _observation(states)
    policy = ExploreEdge(handedness="right", initial_heading="right")
    policy._physical_observation = observation
    policy._previous_known_region = {(1, 0), (1, -1)}
    assert not policy._is_open_straight_approach(observation, (0, 0))
    candidates = [
        (Action.DOWN, (0, 1)),
        (Action.UP, (0, -1)),
        (Action.LEFT, (-1, 0)),
    ]
    action, target = policy._choose_frontier_candidate(observation, (0, 0), candidates)
    assert action is Action.UP
    assert target == (0, -1)
    assert policy._explored_boundary_following


def test_when_no_open_space_or_explored_boundary_use_original_handedness_order():
    states = _free_neighborhood()
    # A known wall disables the open-space rule; no visited region is adjacent
    # to the forward or lateral sides. Left-hand L-F-R order among the supplied
    # legal candidates is RIGHT before DOWN, so RIGHT must win regardless of
    # how many unknown cells either next observation might reveal.
    states[(0, -1)] = CellState.OBSTACLE
    observation = _observation(states)
    policy = ExploreEdge(handedness="left", initial_heading="right")
    policy._physical_observation = observation
    candidates = [
        (Action.RIGHT, (1, 0)),
        (Action.DOWN, (0, 1)),
    ]
    assert policy._choose_frontier_candidate(observation, (0, 0), candidates) == candidates[0]


def test_initial_straight_is_not_vetoed_by_other_directions():
    states = _free_neighborhood()
    observation = _observation(states, visited=((0, 1),))
    policy = ExploreEdge(handedness="left", initial_heading="up")
    policy._physical_observation = observation
    assert policy._allow_initial_straight(observation, (0, 0), (0, -1))



def test_side_wall_ends_cruise_and_restores_hand_priority():
    # Map limits now appear exactly like side walls: no boundary exception.
    current = (31, 17)
    states = {
        current: CellState.FREE,
        (31, 16): CellState.FREE,
        (30, 17): CellState.FREE,
        (31, 18): CellState.FREE,
        (32, 17): CellState.OBSTACLE,
        (32, 18): CellState.OBSTACLE,
        (30, 18): CellState.FREE,
    }
    observation = _observation(states, position=current)
    policy = ExploreEdge(handedness="left", initial_heading="up")
    policy._physical_observation = observation
    policy._previous_known_region = {current, (30, 18), (31, 18)}
    policy._explored_boundary_following = True
    candidates = [
        (Action.LEFT, (30, 17)),
        (Action.UP, (31, 16)),
    ]

    assert not policy._current_hand_side_touches_explored_region(observation, current)
    assert not policy._forward_meets_explored_region(observation, current)
    assert not policy._is_open_straight_approach(observation, current)
    assert policy._choose_frontier_candidate(observation, current, candidates) == candidates[0]
    assert not policy._explored_boundary_following


def test_step_51_blue_b_releases_stale_boundary_mode_and_continues_straight():
    # Reconstructed from the uploaded random_low_32 seed-2026 trace. At
    # (29, 14), heading UP, the forward cell is new. The LEFT candidate would
    # have appeared to touch the explored footprint one cell after moving, but
    # B is not currently alongside that footprint. Candidate-side contact
    # alone must not keep stale boundary-following active.
    current = (29, 14)
    states = _free_neighborhood(current)
    observation = _observation(states, position=current)
    policy = ExploreEdge(handedness="left", initial_heading="up")
    policy._physical_observation = observation
    policy._previous_known_region = {current, (29, 15), (28, 15)}
    policy._explored_boundary_following = True
    candidates = [
        (Action.LEFT, (28, 14)),
        (Action.UP, (29, 13)),
        (Action.RIGHT, (30, 14)),
    ]

    assert not policy._current_hand_side_touches_explored_region(observation, current)
    assert not policy._forward_meets_explored_region(observation, current)
    assert policy._is_open_straight_approach(observation, current)
    assert policy._hand_side_touches_explored_region(
        observation, Action.LEFT, (28, 14)
    )  # this used to lure the stale boundary mode into turning LEFT
    assert policy._choose_frontier_candidate(observation, current, candidates) == candidates[1]
    assert not policy._explored_boundary_following


def test_side_and_diagonal_walls_both_end_open_straight():
    current = (0, 0)
    states = _free_neighborhood(current)
    states[(1, 0)] = CellState.OBSTACLE  # side boundary while heading UP
    observation = _observation(states, position=current)
    policy = ExploreEdge(handedness="left", initial_heading="up")
    policy._physical_observation = observation
    assert not policy._is_open_straight_approach(observation, current)

    states[(1, -1)] = CellState.OBSTACLE  # front-right diagonal
    observation = _observation(states, position=current)
    policy._physical_observation = observation
    assert not policy._is_open_straight_approach(observation, current)

def test_original_edge_remains_a_distinct_unmodified_class():
    edge = Edge(handedness="right", initial_heading="up")
    explore = ExploreEdge(handedness="right", initial_heading="up")
    assert edge.name == "edge"
    assert explore.name == "explore_edge"
    assert edge.get_config()["algorithm"] == "edge"
    assert explore.get_config()["algorithm"] == "explore_edge"
    config = explore.get_config()
    assert not any("gain" in key for key in config)


def test_uploaded_rooms_16_48_step_41_b_turns_up():
    from pathlib import Path

    from algorithms.explore_edge import ExploreEdge
    from maps.map_loader import load_movingai_map
    from simulation.simulator import Simulator

    project_root = Path(__file__).resolve().parents[1]
    grid_map = load_movingai_map(
        project_root / "maps" / "benchmarks" / "movingai" / "rooms" / "rooms_16_48.map"
    )
    policy_a = ExploreEdge(handedness="right", initial_heading="up")
    policy_b = ExploreEdge(handedness="left", initial_heading="down")
    simulator = Simulator(
        grid_map,
        (10, 22),
        (24, 37),
        policy_a,
        policy_b,
        max_steps=4072,
        algorithm_seed=2031,
    )
    simulator.initialize()
    for _ in range(41):
        simulator.step()
    assert simulator.step_count == 41
    assert simulator.agent_b.position == (27, 33)
    record = simulator.step()
    assert record is not None
    assert record.step == 42
    assert record.action_b is Action.UP


def test_uploaded_rooms_16_48_experiment_finishes_without_blocked_moves():
    from pathlib import Path

    from algorithms.explore_edge import ExploreEdge
    from maps.map_loader import load_movingai_map
    from simulation.simulator import Simulator

    project_root = Path(__file__).resolve().parents[1]
    grid_map = load_movingai_map(
        project_root / "maps" / "benchmarks" / "movingai" / "rooms" / "rooms_16_48.map"
    )
    simulator = Simulator(
        grid_map,
        (10, 22),
        (24, 37),
        ExploreEdge(handedness="right", initial_heading="up"),
        ExploreEdge(handedness="left", initial_heading="down"),
        max_steps=4072,
        algorithm_seed=2031,
    )
    summary = simulator.run()
    assert summary.status is not SimulationStatus.TIMEOUT
    assert summary.success
    assert summary.agent_a["blocked_action_count"] == 0
    assert summary.agent_b["blocked_action_count"] == 0


def test_explored_area_following_yields_to_physical_wall_priority():
    # These three local states reconstruct A's reported steps 20, 22 and 29
    # from the earlier seed-2028 trace. The trajectory may differ in v1.3
    # because stale boundary-following is now cleared earlier, so assert the
    # decision geometry rather than brittle absolute step numbers.
    cases = [
        {
            "current": (11, 19),
            "heading": Action.DOWN,
            "explored": {(10, 19), (11, 18), (12, 19)},
            "candidates": [
                (Action.LEFT, (10, 19)),
                (Action.DOWN, (11, 20)),
                (Action.RIGHT, (12, 19)),
            ],
            "expected": Action.DOWN,
        },
        {
            "current": (10, 20),
            "heading": Action.LEFT,
            "explored": {(10, 19), (9, 19), (11, 20)},
            # Physical-wall priority must match Edge, even with an old
            # explored-area-following latch. Edge chooses the first candidate.
            "extra_states": {(11, 21): CellState.OBSTACLE},
            "candidates": [
                (Action.UP, (10, 19)),
                (Action.LEFT, (9, 20)),
                (Action.DOWN, (10, 21)),
            ],
            "expected": Action.UP,
        },
        {
            "current": (7, 16),
            "heading": Action.UP,
            "explored": {(8, 16), (8, 15), (7, 17)},
            "candidates": [
                (Action.RIGHT, (8, 16)),
                (Action.UP, (7, 15)),
                (Action.LEFT, (6, 16)),
            ],
            "expected": Action.UP,
        },
    ]

    for case in cases:
        current = case["current"]
        states = _free_neighborhood(current)
        states.update(case.get("extra_states", {}))
        observation = _observation(states, position=current)
        policy = ExploreEdge(handedness="right", initial_heading=case["heading"])
        policy._physical_observation = observation
        policy._previous_known_region = set(case["explored"])
        # These seed-2028 snapshots were already in an active boundary-follow
        # episode; the v1.3 fix must preserve that episode while contact stays.
        policy._explored_boundary_following = True
        action, _target = policy._choose_frontier_candidate(
            observation, current, case["candidates"]
        )
        assert action is case["expected"]


def test_uploaded_random_low_32_seed2026_replay_completes_in_111_steps():
    from pathlib import Path

    from algorithms.explore_edge import ExploreEdge
    from maps.map_loader import load_movingai_map
    from simulation.simulator import Simulator

    project_root = Path(__file__).resolve().parents[1]
    grid_map = load_movingai_map(
        project_root / "maps" / "benchmarks" / "movingai" / "random" / "random_low_32.map"
    )
    policy_a = ExploreEdge(handedness="right", initial_heading="up")
    policy_b = ExploreEdge(handedness="left", initial_heading="down")
    captured = {}
    original_choose = policy_b._choose_frontier_candidate

    def capture_b_decisions(observation, current, candidates):
        heading_before = policy_b._heading
        result = original_choose(observation, current, candidates)
        if observation.step in {46, 51}:
            captured[observation.step] = (heading_before, result[0])
        return result

    policy_b._choose_frontier_candidate = capture_b_decisions
    simulator = Simulator(
        grid_map,
        (18, 2),
        (27, 19),
        policy_a,
        policy_b,
        max_steps=1840,
        algorithm_seed=2026,
        map_source="movingai",
        map_id="random_low_32",
    )
    summary = simulator.run()
    assert summary.success
    assert captured == {
        46: (Action.DOWN, Action.DOWN),
        51: (Action.LEFT, Action.LEFT),
    }
    assert summary.steps == 111
    assert summary.agent_a["blocked_action_count"] == 0
    assert summary.agent_b["blocked_action_count"] == 0
    assert summary.agent_a["blocked_obstacle_count"] == 0
    assert summary.agent_b["blocked_obstacle_count"] == 0
