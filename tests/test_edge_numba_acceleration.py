import random

import numpy as np
import pytest

import algorithms.edge as edge_module
from algorithms.edge import Edge, _RasterPositionSet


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


@pytest.mark.skipif(edge_module._njit is None, reason="Numba acceleration is optional")
@pytest.mark.parametrize("handedness", ["left", "right"])
def test_numba_outer_cycle_matches_python_reference(monkeypatch, handedness):
    for seed in range(40):
        free = _connected_shape(8100 + seed)
        mask, origin = _raster(free)
        start = min(free, key=lambda p: (p[1], p[0]))
        reachable = _RasterPositionSet(mask, origin, len(free))

        accelerated = Edge(handedness=handedness)
        accelerated._trace_outer_face(start, reachable)
        accelerated_cycle = list(accelerated._edge_cycle)
        accelerated_index = dict(accelerated._edge_cycle_first)
        accelerated_state_index = dict(accelerated._edge_cycle_state_first)

        with monkeypatch.context() as context:
            context.setattr(edge_module, "_njit", None)
            reference = Edge(handedness=handedness)
            reference._trace_outer_face(start, reachable)
            assert list(reference._edge_cycle) == accelerated_cycle
            assert dict(reference._edge_cycle_first) == accelerated_index
            assert dict(reference._edge_cycle_state_first) == accelerated_state_index


def test_connected_production_path_does_not_run_global_exterior_flood(monkeypatch):
    free = {(x, y) for x in range(24) for y in range(18)}
    policy = Edge(handedness="left")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = free
    observation = type("Observation", (), {
        "position": (12, 9),
        "latest_observation": type("Local", (), {"step": 0, "cells": ()})(),
    })()

    def forbidden(*args, **kwargs):
        raise AssertionError("connected fast path must not flood the full raster")

    monkeypatch.setattr(edge_module, "_binary_propagation", forbidden)
    monkeypatch.setattr(edge_module, "_binary_dilation", forbidden)
    policy._prepare_outer_cycle(observation)
    assert policy._edge_free_connected
    assert policy._edge_cycle
    assert len(policy._edge_cycle_first) > 0


def test_lazy_exterior_view_matches_expected_open_rectangle():
    free = {(x, y) for x in range(5) for y in range(4)}
    policy = Edge(handedness="left")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = free
    observation = type("Observation", (), {
        "position": (2, 2),
        "latest_observation": type("Local", (), {"step": 0, "cells": ()})(),
    })()
    policy._prepare_outer_cycle(observation)
    exterior = policy._edge_exterior
    assert (2, -1) in exterior
    assert (-1, 2) in exterior
    assert (2, 2) not in exterior
    assert len(exterior) > 0


def test_connected_fast_path_works_without_scipy(monkeypatch):
    free = {(x, y) for x in range(8) for y in range(7)}
    policy = Edge(handedness="right")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = free
    observation = type("Observation", (), {
        "position": (3, 3),
        "latest_observation": type("Local", (), {"step": 0, "cells": ()})(),
    })()
    monkeypatch.setattr(edge_module, "_scipy_label", None)
    monkeypatch.setattr(edge_module, "_binary_propagation", None)
    monkeypatch.setattr(edge_module, "_binary_dilation", None)
    policy._prepare_outer_cycle(observation)
    assert policy._edge_free_connected
    assert set(policy._edge_cycle)
