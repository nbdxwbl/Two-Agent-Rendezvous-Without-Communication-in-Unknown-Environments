from __future__ import annotations

import random
from collections import defaultdict
from types import SimpleNamespace

import numpy as np
import pytest

import algorithms.edge as edge_module
from algorithms.directional_search import action_between
from algorithms.edge import Edge, _RasterPositionSet
from simulation.records import Action, CellState, ObservationCell


def _connected_shape(seed: int, steps: int = 90):
    rng = random.Random(seed)
    free = {(0, 0)}
    for _ in range(steps):
        x, y = rng.choice(tuple(free))
        dx, dy = rng.choice(((0, -1), (1, 0), (0, 1), (-1, 0)))
        free.add((x + dx, y + dy))
    return free


def _raster(free):
    min_x = min(x for x, _ in free)
    max_x = max(x for x, _ in free)
    min_y = min(y for _, y in free)
    max_y = max(y for _, y in free)
    mask = np.zeros((max_y - min_y + 1, max_x - min_x + 1), dtype=bool)
    for x, y in free:
        mask[y - min_y, x - min_x] = True
    return mask, (min_x, min_y)


@pytest.mark.parametrize("handedness", ["left", "right"])
@pytest.mark.parametrize("backend", ["numba", "python"])
def test_cycle_state_index_matches_each_directed_occurrence(
    monkeypatch, handedness, backend
):
    if backend == "numba" and edge_module._njit is None:
        pytest.skip("Numba acceleration is optional")
    if backend == "python":
        monkeypatch.setattr(edge_module, "_njit", None)

    free = _connected_shape(8100)
    mask, origin = _raster(free)
    reachable = _RasterPositionSet(mask, origin, len(free))
    policy = Edge(handedness=handedness)
    start = min(free, key=lambda p: (p[1], p[0]))
    policy._trace_outer_face(start, reachable)

    cycle = list(policy._edge_cycle)
    state_index = dict(policy._edge_cycle_state_first)
    assert len(state_index) == len(cycle)

    # A cycle state's incoming heading is the actual move from its predecessor.
    for index, position in enumerate(cycle):
        incoming = action_between(cycle[index - 1], position)
        assert state_index[(position, incoming)] == index

    # The chosen random connected shape has articulation/repeated positions.
    occurrences = defaultdict(list)
    for (position, heading), index in state_index.items():
        occurrences[position].append((heading, index))
    repeated = next(
        (position, values)
        for position, values in occurrences.items()
        if len(values) > 1
    )
    position, values = repeated
    first_position_index = policy._edge_cycle_first[position]
    heading, expected_index = next(
        (heading, index) for heading, index in values
        if index != first_position_index
    )

    # Re-entry at the same coordinate must choose the occurrence whose
    # incoming heading matches the agent, not the first coordinate occurrence.
    policy._edge_free_cells_cache = free
    policy._edge_cycle_dirty = False
    policy._edge_last_observation_step = 0
    policy._heading = heading
    observation = SimpleNamespace(
        position=position,
        latest_observation=SimpleNamespace(step=0, cells=()),
    )
    action = policy._edge_action_from_current(observation, position)
    expected_target = cycle[(expected_index + 1) % len(cycle)]
    assert action is action_between(position, expected_target)
    assert policy._edge_cycle_index == (expected_index + 1) % len(cycle)


def _ring_with_interior_spur():
    ring = (
        {(x, 0) for x in range(7)}
        | {(x, 6) for x in range(7)}
        | {(0, y) for y in range(7)}
        | {(6, y) for y in range(7)}
    )
    return ring | {(3, 1), (3, 2)}


def _connected_observation(free, position, step, cells=()):
    return SimpleNamespace(
        position=position,
        latest_observation=SimpleNamespace(step=step, cells=tuple(cells)),
    )


def test_interior_free_delta_keeps_exact_outer_orbit_without_retrace():
    free = _ring_with_interior_spur()
    policy = Edge(handedness="left")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = set(free)
    initial = _connected_observation(free, (3, 2), 0)
    policy._prepare_outer_cycle(initial)
    original_cycle = list(policy._edge_cycle)
    original_generation = policy._edge_trace_generation

    # This cell extends the interior spur but is not adjacent to any state on
    # the current outer orbit. The deterministic successor of every orbit
    # state is therefore unchanged.
    new_cell = ObservationCell((3, 3), CellState.FREE)
    observation = _connected_observation(free | {(3, 3)}, (3, 2), 1, (new_cell,))
    policy._prepare_outer_cycle(observation)

    assert (3, 3) in policy._edge_free_cells_cache
    assert not policy._edge_cycle_dirty
    assert list(policy._edge_cycle) == original_cycle
    assert policy._edge_trace_generation == original_generation
    assert len(policy._edge_reachable_cells) == len(policy._edge_free_cells_cache)
    assert (3, 3) in policy._edge_reachable_cells
    assert (3, 3) not in policy._edge_exterior

    # A fresh full build over the enlarged graph must produce the same orbit.
    reference = Edge(handedness="left")
    reference._incremental_cache_ready = True
    reference._known_free_cells_cache = set(free | {(3, 3)})
    reference._prepare_outer_cycle(_connected_observation(free | {(3, 3)}, (3, 2), 0))
    assert list(reference._edge_cycle) == original_cycle


def test_new_free_touching_outer_orbit_still_triggers_exact_rebuild():
    free = _ring_with_interior_spur()
    policy = Edge(handedness="left")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = set(free)
    policy._prepare_outer_cycle(_connected_observation(free, (3, 2), 0))
    original_generation = policy._edge_trace_generation

    new_cell = ObservationCell((3, -1), CellState.FREE)
    enlarged = free | {(3, -1)}
    policy._prepare_outer_cycle(
        _connected_observation(enlarged, (3, 0), 1, (new_cell,))
    )

    assert policy._edge_cycle_dirty is False
    assert policy._edge_trace_generation > original_generation
    assert (3, -1) in policy._edge_cycle_first


def test_edge_mask_expansion_is_geometric_and_preserves_absolute_coordinates():
    policy = Edge(handedness="left")
    policy._edge_free_cells_cache = {(0, 0), (1, 0)}
    policy._rebuild_edge_free_mask()
    initial_shape = policy._edge_free_mask.shape

    policy._expand_edge_free_mask((2, 0))
    first_shape = policy._edge_free_mask.shape
    assert first_shape[1] >= initial_shape[1] * 2
    assert policy._edge_free_mask[0, 2 - policy._edge_mask_origin[0]]

    policy._expand_edge_free_mask((-1, 0))
    second_shape = policy._edge_free_mask.shape
    assert second_shape[1] >= first_shape[1] * 2
    assert policy._edge_mask_origin[0] <= -1
    assert policy._edge_free_mask[0, -1 - policy._edge_mask_origin[0]]
    assert policy._edge_free_mask[0, 0 - policy._edge_mask_origin[0]]
    assert policy._edge_free_mask[0, 1 - policy._edge_mask_origin[0]]
    assert policy._edge_mask_reallocations == 2


@pytest.mark.skipif(edge_module._njit is None, reason="Numba acceleration is optional")
def test_numba_trace_state_buffer_grows_only_to_observed_orbit_size():
    length = 300
    mask = np.ones((1, length), dtype=bool)
    reachable = _RasterPositionSet(mask, (0, 0), length)
    policy = Edge(handedness="left")
    policy._trace_outer_face((0, 0), reachable)

    # A one-cell-wide corridor has a long out-and-back orbit. The initial
    # buffer is sized from the raster perimeter rather than V or 4V, so this
    # corridor fits without an unnecessary area-sized allocation.
    assert len(policy._edge_cycle) == 2 * length - 2
    assert policy._edge_trace_overflow_retries == 0
    assert policy._edge_trace_states.shape[0] == 2 * (mask.shape[0] + mask.shape[1])
    assert policy._edge_trace_states.shape[0] < 4 * length
    assert policy._edge_trace_count <= policy._edge_trace_states.shape[0]
    assert policy._edge_trace_seen.shape[:2] == mask.shape


def test_cycle_reentry_with_unmatched_heading_does_not_reuse_stale_occurrence():
    free = _connected_shape(8100)
    mask, origin = _raster(free)
    policy = Edge(handedness="left")
    policy._trace_outer_face(
        min(free, key=lambda p: (p[1], p[0])),
        _RasterPositionSet(mask, origin, len(free)),
    )
    cycle = list(policy._edge_cycle)
    state_index = dict(policy._edge_cycle_state_first)
    occurrences = defaultdict(list)
    for (position, heading), index in state_index.items():
        occurrences[position].append((heading, index))
    position, values = next(
        (position, values) for position, values in occurrences.items()
        if len(values) > 1
    )
    valid_headings = {heading for heading, _ in values}
    unmatched_heading = next(
        heading for heading in (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)
        if heading not in valid_headings
    )
    first_index = policy._edge_cycle_first[position]

    policy._edge_free_cells_cache = free
    policy._edge_cycle_dirty = False
    policy._edge_last_observation_step = 0
    policy._heading = unmatched_heading
    # A missing cursor is the normal state after the contour is rebuilt or
    # the agent must rejoin it from a BFS approach route.
    policy._edge_cycle_index = None
    observation = SimpleNamespace(
        position=position,
        latest_observation=SimpleNamespace(step=0, cells=()),
    )

    action = policy._edge_action_from_current(observation, position)
    expected_target = cycle[(first_index + 1) % len(cycle)]
    assert action is action_between(position, expected_target)
    assert policy._edge_cycle_index == (first_index + 1) % len(cycle)


@pytest.mark.parametrize("handedness", ["left", "right"])
def test_changed_successor_retraces_only_suffix_and_matches_full_reference(handedness):
    free = _connected_shape(0, steps=60)
    added = (-1, -2)
    current = (-1, -1)
    assert current in free and added not in free

    policy = Edge(handedness=handedness)
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = set(free)
    policy._prepare_outer_cycle(_connected_observation(free, current, 0))
    old_trace_count = policy._edge_trace_count
    old_cycle = list(policy._edge_cycle)

    policy._prepare_outer_cycle(
        _connected_observation(
            free | {added}, current, 1,
            (ObservationCell(added, CellState.FREE),),
        )
    )

    assert policy._edge_cycle_dirty is False
    assert policy._edge_trace_suffix_updates == 1
    assert policy._edge_trace_last_retrace_prefix is not None
    assert 0 < policy._edge_trace_last_retrace_prefix < old_trace_count

    reference = Edge(handedness=handedness)
    reference._incremental_cache_ready = True
    reference._known_free_cells_cache = set(free | {added})
    reference._prepare_outer_cycle(
        _connected_observation(free | {added}, current, 0)
    )
    assert list(policy._edge_cycle) == list(reference._edge_cycle)
    assert dict(policy._edge_cycle_first) == dict(reference._edge_cycle_first)
    assert dict(policy._edge_cycle_state_first) == dict(reference._edge_cycle_state_first)


@pytest.mark.parametrize("handedness", ["left", "right"])
def test_sequential_incremental_updates_match_full_rebuild(handedness):
    for seed in range(10):
        free = _connected_shape(seed, steps=40)
        current = min(free, key=lambda p: (p[1], p[0]))
        policy = Edge(handedness=handedness)
        policy._incremental_cache_ready = True
        policy._known_free_cells_cache = set(free)
        policy._prepare_outer_cycle(_connected_observation(free, current, 0))

        for step in range(1, 4):
            min_x = min(x for x, _ in free)
            max_x = max(x for x, _ in free)
            min_y = min(y for _, y in free)
            max_y = max(y for _, y in free)
            candidates = []
            for y in range(min_y - 1, max_y + 2):
                for x in range(min_x - 1, max_x + 2):
                    candidate = (x, y)
                    if candidate in free:
                        continue
                    neighbors = [n for n in policy._neighbors(candidate) if n in free]
                    if neighbors:
                        candidates.append((candidate, sorted(neighbors)))
            if not candidates:
                break

            candidate, neighbors = candidates[(seed + step) % len(candidates)]
            current = neighbors[0]
            free.add(candidate)
            policy._prepare_outer_cycle(
                _connected_observation(
                    free, current, step,
                    (ObservationCell(candidate, CellState.FREE),),
                )
            )

            reference = Edge(handedness=handedness)
            reference._incremental_cache_ready = True
            reference._known_free_cells_cache = set(free)
            reference._prepare_outer_cycle(_connected_observation(free, current, 0))
            assert list(policy._edge_cycle) == list(reference._edge_cycle)
            assert dict(policy._edge_cycle_first) == dict(reference._edge_cycle_first)
            assert dict(policy._edge_cycle_state_first) == dict(reference._edge_cycle_state_first)


@pytest.mark.skipif(edge_module._njit is None, reason="Numba acceleration is optional")
def test_dense_large_raster_trace_buffer_scales_with_perimeter():
    size = 256
    mask = np.ones((size, size), dtype=bool)
    reachable = _RasterPositionSet(mask, (0, 0), size * size)
    policy = Edge(handedness="left")
    policy._trace_outer_face((0, 0), reachable)

    assert len(policy._edge_cycle) == 4 * size - 4
    assert policy._edge_trace_states.shape[0] == 4 * size
    assert policy._edge_trace_states.shape[0] < size * size // 8


@pytest.mark.skipif(edge_module._njit is None, reason="Numba acceleration is optional")
def test_maze_like_snake_contour_grows_buffer_and_keeps_exact_tree_orbit(monkeypatch):
    size = 40
    mask = np.zeros((size, size), dtype=bool)
    for y in range(0, size, 2):
        mask[y, :] = True
    for y in range(1, size - 1, 2):
        x = size - 1 if ((y - 1) // 2) % 2 == 0 else 0
        mask[y, x] = True

    free_count = int(mask.sum())
    reachable = _RasterPositionSet(mask, (0, 0), free_count)
    policy = Edge(handedness="left")
    policy._trace_outer_face((0, 0), reachable)

    # The snake is a tree with V-1 edges, so its outer-face walk traverses
    # every edge in both directions. Its orbit is intentionally much larger
    # than the bounding-box perimeter estimate and exercises geometric growth.
    assert len(policy._edge_cycle) == 2 * (free_count - 1)
    assert policy._edge_trace_overflow_retries > 0
    assert policy._edge_trace_states.shape[0] >= policy._edge_trace_count
    assert policy._edge_trace_states.shape[0] <= 4 * free_count

    reference = Edge(handedness="left")
    monkeypatch.setattr(edge_module, "_njit", None)
    reference._trace_outer_face(
        (0, 0), _RasterPositionSet(mask, (0, 0), free_count)
    )
    assert list(policy._edge_cycle) == list(reference._edge_cycle)
    assert policy._edge_cycle_state_first == reference._edge_cycle_state_first
