from __future__ import annotations

import random

from algorithms.directional_search import (
    ACTION_DELTAS,
    PrivateKnownMapIndex,
    is_known_frontier,
    known_free_bfs_first_frontier,
    known_free_shortest_path,
    known_map_bfs_tree,
    reconstruct_known_map_path,
)
from algorithms.greedy_frontier import GreedyFrontierExplorationPolicy
from algorithms.info_frontier import InformationGainFrontierPolicy
from maps.map_generator import generate_empty_map
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.records import Action, CellState


class Observation:
    def __init__(self, position, known, visited=(), version=1):
        self.position = position
        self._known = dict(known)
        self._visited = set(visited)
        self.known_map_version = version
        self.step = 0

    def known_state(self, position):
        return self._known.get(position)

    def has_visited(self, position):
        return position in self._visited


def _reference_info(policy, observation):
    parent, distance, visit_order = known_map_bfs_tree(
        observation, observation.position, policy._heading, policy.handedness
    )
    best = None
    best_key = None
    fallback = None
    for order_index, candidate in enumerate(visit_order):
        if candidate == observation.position or observation.has_visited(candidate):
            continue
        if observation.known_state(candidate) is not CellState.FREE:
            continue
        if fallback is None:
            path = reconstruct_known_map_path(parent, candidate)
            if path is not None:
                fallback = candidate, path
        if not is_known_frontier(observation, candidate):
            continue
        x, y = candidate
        gain = sum(
            observation.known_state((x + dx, y + dy)) is None
            or observation.known_state((x + dx, y + dy)) is CellState.UNKNOWN
            for dx, dy in ACTION_DELTAS.values()
        )
        if gain <= 0:
            continue
        d = distance[candidate]
        score = gain / (d + 1)
        key = (-score, -gain, d, order_index)
        if best_key is None or key < best_key:
            best_key = key
            path = reconstruct_known_map_path(parent, candidate)
            best = (candidate, path, gain, score)
    return best if best is not None else (
        (fallback[0], fallback[1], 0, 0.0) if fallback else None
    )


def test_info_layered_search_matches_full_bfs_reference_on_random_private_maps():
    rng = random.Random(20261122)
    actions = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)
    for case in range(300):
        known = {}
        for x in range(-5, 6):
            for y in range(-5, 6):
                if rng.random() < 0.68:
                    known[(x, y)] = rng.choice((CellState.FREE, CellState.OBSTACLE))
        free = [p for p, state in known.items() if state is CellState.FREE]
        if not free:
            continue
        start = rng.choice(free)
        visited = {p for p in free if rng.random() < 0.4}
        observation = Observation(start, known, visited, version=case + 1)
        policy = InformationGainFrontierPolicy(rng.choice(("left", "right")))
        policy._heading = rng.choice(actions)
        actual = policy._select_target(observation)
        expected = _reference_info(policy, observation)
        assert actual == expected, (case, actual, expected)


def test_greedy_early_bfs_matches_full_tree_selection_on_random_private_maps():
    rng = random.Random(20261123)
    actions = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)
    for case in range(300):
        known = {}
        for x in range(-5, 6):
            for y in range(-5, 6):
                if rng.random() < 0.7:
                    known[(x, y)] = rng.choice((CellState.FREE, CellState.OBSTACLE))
        free = [p for p, state in known.items() if state is CellState.FREE]
        if not free:
            continue
        start = rng.choice(free)
        observation = Observation(start, known, version=case + 1)
        heading = rng.choice(actions)
        handedness = rng.choice(("left", "right"))
        policy = GreedyFrontierExplorationPolicy(handedness)
        policy._heading = heading
        expected = None
        parent, _, visit_order = known_map_bfs_tree(
            observation, start, heading, handedness
        )
        for candidate in visit_order:
            if candidate != start and is_known_frontier(observation, candidate):
                expected = reconstruct_known_map_path(parent, candidate)
                break
        index = policy._map_index.update(observation)
        actual = known_free_bfs_first_frontier(
            index.free_cells, index.frontier_gain, start, heading, handedness
        )
        assert actual == expected, (case, actual, expected)


def test_private_map_index_incrementally_matches_full_rebuild_after_each_observation():
    grid = generate_empty_map(9, 9)
    environment = Environment(grid)
    agent = Agent("A", (1, 1), retain_history=False)
    index = PrivateKnownMapIndex()
    positions = ((1, 1), (2, 1), (3, 1), (3, 2), (4, 2), (4, 3), (5, 3))

    for step, position in enumerate(positions):
        agent.position = position
        agent.visited_cells.add(position)
        agent.update_observation(
            environment.observe(position, observer_id="A", step=step)
        )
        observation = agent.decision_view(step)
        index.update(observation)

        states = dict(observation._iter_known_items())
        expected_free = {
            p for p, state in states.items() if state is CellState.FREE
        }
        expected_gain = {}
        for p in expected_free:
            x, y = p
            gain = sum(
                states.get((x + dx, y + dy)) is None
                or states.get((x + dx, y + dy)) is CellState.UNKNOWN
                for dx, dy in ACTION_DELTAS.values()
            )
            if gain:
                expected_gain[p] = gain
        assert index.free_cells == expected_free
        assert index.frontier_gain == expected_gain


def test_targeted_shortest_path_matches_full_bfs_tree_path():
    rng = random.Random(20261124)
    actions = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)
    for _ in range(200):
        free = {
            (x, y) for x in range(12) for y in range(12)
            if rng.random() < 0.72
        }
        if not free:
            continue
        start = rng.choice(tuple(free))
        goal = rng.choice(tuple(free))
        heading = rng.choice(actions)
        handedness = rng.choice(("left", "right"))
        known = {p: CellState.FREE for p in free}
        observation = Observation(start, known)
        parent, _, _ = known_map_bfs_tree(observation, start, heading, handedness)
        expected = reconstruct_known_map_path(parent, goal)
        actual = known_free_shortest_path(free, start, goal, heading, handedness)
        assert actual == expected


def test_info_unvisited_frontier_cache_matches_full_rebuild_after_each_step():
    """The policy's candidate cache must match the private map after local deltas."""
    grid = generate_empty_map(10, 10)
    environment = Environment(grid)
    agent = Agent("A", (1, 1), retain_history=False)
    policy = InformationGainFrontierPolicy("left")
    positions = ((1, 1), (2, 1), (3, 1), (3, 2), (4, 2), (4, 3), (5, 3))

    for step, position in enumerate(positions):
        agent.position = position
        agent.visited_cells.add(position)
        agent.update_observation(
            environment.observe(position, observer_id="A", step=step)
        )
        observation = agent.decision_view(step)
        policy._ensure_index(observation)

        expected = {
            p: gain
            for p, gain in policy._map_index.frontier_gain.items()
            if not observation.has_visited(p)
        }
        expected_counts = [0, 0, 0, 0, 0]
        for gain in expected.values():
            expected_counts[gain] += 1
        assert policy._unvisited_frontiers == expected
        assert policy._unvisited_frontier_counts == expected_counts


def test_info_search_stops_after_nearest_representative_of_single_gain_class():
    """Many equivalent Frontiers should not force a full known-map BFS."""
    length = 5000
    known = {(x, 0): CellState.FREE for x in range(length)}
    known[(length, 0)] = CellState.OBSTACLE
    observation = Observation((0, 0), known, visited={(0, 0)}, version=1)
    policy = InformationGainFrontierPolicy("left")
    policy._heading = Action.UP

    selected = policy._select_target(observation)

    assert selected is not None
    assert selected[0] == (1, 0)
    assert selected[2] == 2
    assert policy._last_frontier_candidates == length - 1
    assert policy._last_search_nodes <= 2
