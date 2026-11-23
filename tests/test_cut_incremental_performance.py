from collections import deque
from types import SimpleNamespace
import random

import pytest

from algorithms.cut_dfs import CutDFS
from maps.map_generator import generate_random_map
from simulation.records import CellState, ObservationCell


class _IncrementalObservation:
    def __init__(self, states, visited, position, step, cells, version):
        self._states = states
        self.visited_cells = tuple(visited)
        self.position = position
        self.step = step
        self.latest_observation = SimpleNamespace(cells=tuple(cells))
        self.known_map_version = version
        self.visited_cell_count = len(visited)
        self.known_cells = tuple(ObservationCell(p, s) for p, s in states.items())
        self.known_free_cells = tuple(
            p for p, state in states.items() if state is CellState.FREE
        )

    def known_state(self, position):
        return self._states.get(position)

    def has_visited(self, position):
        return position in self.visited_cells

    def _iter_known_items(self):
        return iter(self._states.items())


def _full_pruning_reference(observation, pruned):
    visible = {
        position for position, state in observation._states.items()
        if state is not CellState.UNKNOWN
    }
    if not visible:
        return set()
    min_x = min(x for x, _ in visible) - 1
    max_x = max(x for x, _ in visible) + 1
    min_y = min(y for _, y in visible) - 1
    max_y = max(y for _, y in visible) + 1

    water = {(min_x, min_y)}
    queue = deque(water)
    while queue:
        x, y = queue.popleft()
        for neighbor in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
            nx, ny = neighbor
            if (
                min_x <= nx <= max_x
                and min_y <= ny <= max_y
                and neighbor not in visible
                and neighbor not in water
            ):
                water.add(neighbor)
                queue.append(neighbor)

    enclosed = {
        (x, y)
        for x in range(min_x + 1, max_x)
        for y in range(min_y + 1, max_y)
        if (x, y) not in visible and (x, y) not in water
    }
    free_unvisited = {
        position
        for position, state in observation._states.items()
        if state is CellState.FREE
        and position not in observation.visited_cells
        and position not in pruned
    }
    captured_free = {
        position for position in free_unvisited
        if all(
            neighbor in visible or neighbor in enclosed
            for neighbor in (
                (position[0], position[1] - 1),
                (position[0] + 1, position[1]),
                (position[0], position[1] + 1),
                (position[0] - 1, position[1]),
            )
        )
    }
    return (enclosed | captured_free) - pruned


def test_incremental_pruning_matches_full_flood_reference_over_walks():
    for seed in range(50):
        grid = generate_random_map(
            16, 16, 0.22, seed=seed, ensure_connected=True
        )
        component = max(grid.connected_components(4), key=len)
        current = random.Random(seed).choice(sorted(component))
        visited = {current}
        states = {}
        version = 0
        policy = CutDFS()

        for step in range(80):
            x, y = current
            cells = []
            for dx, dy in (
                (0, 0), (0, -1), (1, 0), (0, 1), (-1, 0)
            ):
                position = (x + dx, y + dy)
                state = (
                    CellState.FREE if grid.is_free(position)
                    else CellState.OBSTACLE
                )
                cells.append(ObservationCell(position, state))
                if position not in states:
                    version += 1
                states[position] = state

            observation = _IncrementalObservation(
                states, visited, current, step, cells, version
            )
            assert policy._refresh_incremental_caches(observation)
            groups = policy._enclosed_components(observation)
            actual = set().union(*groups) if groups else set()
            expected = _full_pruning_reference(observation, policy._pruned_cells)
            assert actual == expected

            policy._pruned_cells.update(expected)
            policy._known_free_unvisited_cache.difference_update(expected)
            policy._newly_free_unvisited_since_scan.difference_update(expected)
            affected = set(expected)
            for position in expected:
                affected.update(policy._neighbors(position))
            policy._refresh_frontier_index(observation, affected)

            neighbors = [
                position for position in (
                    (current[0], current[1] - 1),
                    (current[0] + 1, current[1]),
                    (current[0], current[1] + 1),
                    (current[0] - 1, current[1]),
                )
                if grid.is_free(position)
            ]
            if not neighbors:
                break
            current = random.Random(seed * 1000 + step).choice(neighbors)
            visited.add(current)


def test_tree_like_visibility_addition_skips_full_topology_flood():
    states = {}
    visited = {(5, 5)}
    policy = CutDFS()

    def make_observation(position, step, cells, version):
        for cell in cells:
            states[cell.position] = cell.state
        return _IncrementalObservation(
            states, visited, position, step, cells, version
        )

    def cross(position):
        x, y = position
        return tuple(
            ObservationCell((x + dx, y + dy), CellState.FREE)
            for dx, dy in ((0, 0), (0, -1), (1, 0), (0, 1), (-1, 0))
        )

    first_cells = cross((5, 5))
    first_version = len(first_cells)
    first = make_observation((5, 5), 0, first_cells, first_version)
    policy._refresh_incremental_caches(first)
    policy._enclosed_components(first)
    assert policy._last_enclosed_detection_was_full
    assert not policy._topology_dirty

    visited.add((5, 6))
    # The latest local update contributes one new visible cell attached to the
    # existing footprint by a single edge. The other four cells in a real
    # observation cross would already have been seen on an overlapping route.
    second_cells = (ObservationCell((5, 7), CellState.FREE),)
    first_version += 1
    second = make_observation((5, 6), 1, second_cells, first_version)
    policy._refresh_incremental_caches(second)
    assert not policy._topology_dirty
    policy._enclosed_components(second)
    assert not policy._last_enclosed_detection_was_full



def test_leaf_visible_cell_can_still_split_four_connected_unknown():
    # The center has exactly one visible four-neighbor (north), so a visible
    # graph-cycle heuristic would incorrectly skip the topology scan. The
    # three remaining UNKNOWN cardinal neighbors are disconnected around the
    # center because all four diagonal detours are already visible.
    center = (0, 0)
    visible = {
        (0, -1),       # north: the only visible cardinal neighbor
        (1, -1),       # NE
        (1, 1),        # SE
        (-1, 1),       # SW
        (-1, -1),      # NW
    }
    assert CutDFS._visible_addition_may_split_unknown(center, visible)


def test_local_unknown_ring_detour_is_a_safe_topology_skip():
    # With the full 8-cell ring UNKNOWN, all UNKNOWN cardinal neighbors remain
    # connected after the center is observed, so a global flood is unnecessary.
    assert not CutDFS._visible_addition_may_split_unknown((0, 0), set())


def test_new_cells_in_one_batch_are_checked_sequentially():
    # q1 is harmless while q2 remains UNKNOWN; after q1 is inserted, q2 becomes
    # an articulation candidate. Testing both against the final visible set
    # would incorrectly treat q1 and q2 as if they had disappeared together.
    visible = {
        (-2, -1), (-2, 0), (-2, 2), (-1, -2), (-1, 0), (-1, 1),
        (-1, 2), (0, -1), (0, 1), (0, 2), (1, -1), (1, 2),
        (2, -2), (2, 1), (2, 2), (3, -2), (3, -1), (3, 0),
    }
    q1 = (0, 0)
    q2 = (1, 0)
    assert not CutDFS._visible_addition_may_split_unknown(q1, visible)
    visible.add(q1)
    assert CutDFS._visible_addition_may_split_unknown(q2, visible)


def test_local_ring_rule_matches_all_256_visibility_patterns():
    ring = (
        (0, -1), (1, -1), (1, 0), (1, 1),
        (0, 1), (-1, 1), (-1, 0), (-1, -1),
    )
    cardinal = (0, 2, 4, 6)
    for mask in range(1 << 8):
        visible = {ring[i] for i in range(8) if mask & (1 << i)}
        unknown_cardinal = [i for i in cardinal if ring[i] not in visible]
        if len(unknown_cardinal) <= 1:
            expected_may_split = False
        else:
            available = [ring[i] not in visible for i in range(8)]
            reached = {unknown_cardinal[0]}
            queue = [unknown_cardinal[0]]
            head = 0
            while head < len(queue):
                index = queue[head]
                head += 1
                for neighbor in ((index - 1) & 7, (index + 1) & 7):
                    if available[neighbor] and neighbor not in reached:
                        reached.add(neighbor)
                        queue.append(neighbor)
            expected_may_split = any(i not in reached for i in unknown_cardinal[1:])
        assert CutDFS._visible_addition_may_split_unknown((0, 0), visible) is expected_may_split


@pytest.mark.parametrize("use_scipy", [True, False])
def test_large_enclosed_component_uses_exact_row_cache(monkeypatch, use_scipy):
    import algorithms.cut_dfs as cut_module

    if not use_scipy:
        monkeypatch.setattr(cut_module, "_scipy_label", None)
    elif cut_module._scipy_label is None:
        pytest.skip("optional SciPy accelerator is not installed")

    states = {}
    side = 128
    for x in range(side):
        states[(x, 0)] = CellState.OBSTACLE
        states[(x, side - 1)] = CellState.OBSTACLE
    for y in range(side):
        states[(0, y)] = CellState.OBSTACLE
        states[(side - 1, y)] = CellState.OBSTACLE
    cells = tuple(ObservationCell(p, s) for p, s in states.items())
    observation = _IncrementalObservation(
        states, set(), (1, 1), 0, cells, len(states)
    )
    policy = CutDFS()
    policy._refresh_incremental_caches(observation)
    groups = policy._enclosed_components(observation)
    actual = set().union(*groups) if groups else set()
    expected = {
        (x, y)
        for x in range(1, side - 1)
        for y in range(1, side - 1)
    }
    assert actual == expected
    assert policy._is_enclosed_unknown((side // 2, side // 2))
    assert not policy._is_enclosed_unknown((-1, -1))
