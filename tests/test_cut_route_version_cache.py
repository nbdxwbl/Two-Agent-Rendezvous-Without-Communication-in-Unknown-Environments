from types import SimpleNamespace

import pytest

import algorithms.cut_dfs as cut_dfs_module
from algorithms.cut_dfs import CutDFS
from simulation.records import Action, CellState


def _route_observation(*, map_version: int, free_version: int):
    states = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
    }
    return SimpleNamespace(
        position=(0, 0),
        known_map_version=map_version,
        known_free_version=free_version,
        known_free_cells=tuple(states),
        known_state=lambda position: states.get(position),
    )


def _prepare_cached_route(policy: CutDFS, free_version: int = 7) -> None:
    policy._route_target = (2, 0)
    policy._route_kind = "stack"
    policy._route_path = [(0, 0), (1, 0), (2, 0)]
    policy._route_map_version = free_version
    policy._heading = Action.UP


def test_obstacle_only_map_change_does_not_replan_cut_route(monkeypatch):
    policy = CutDFS("left")
    _prepare_cached_route(policy)
    calls = []

    def unexpected_replan(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("Obstacle-only discovery must not replan a FREE route")

    monkeypatch.setattr(policy, "_known_free_path", unexpected_replan)
    observation = _route_observation(map_version=12, free_version=7)

    action = policy._advance_route(observation)

    assert action is Action.RIGHT
    assert calls == []
    assert policy._route_map_version == 7
    assert policy._path_replan_skips_obstacle_only == 1


def test_new_free_cell_invalidates_cut_route_cache(monkeypatch):
    policy = CutDFS("left")
    _prepare_cached_route(policy)
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = {(0, 0), (1, 0), (2, 0), (1, 1)}
    calls = []

    def replan(start, goal, heading):
        calls.append((start, goal, heading))
        return [(0, 0), (1, 0), (2, 0)]

    monkeypatch.setattr(policy, "_known_free_path", replan)
    observation = _route_observation(map_version=13, free_version=8)

    action = policy._advance_route(observation)

    assert action is Action.RIGHT
    assert len(calls) == 1
    assert policy._route_map_version == 8
    assert policy._path_replan_skips_obstacle_only == 0


def test_cut_route_start_records_known_free_version():
    policy = CutDFS("left")
    observation = _route_observation(map_version=21, free_version=12)

    policy._start_route((2, 0), "stack", [(0, 0), (1, 0), (2, 0)], observation)

    assert policy._route_map_version == 12
    assert policy._route_observed_map_version == 21


def test_legacy_observation_falls_back_to_known_map_version():
    policy = CutDFS("left")
    legacy = SimpleNamespace(known_map_version=19)

    assert policy._route_free_version(legacy) == 19


def test_direction_arrays_are_reused_for_same_heading():
    if cut_dfs_module._np is None or cut_dfs_module._njit is None:
        pytest.skip("NumPy and Numba are required for the compiled BFS cache test")
    policy = CutDFS("left")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = {(0, 0), (1, 0), (2, 0)}
    policy._rebuild_route_free_mask()

    first_path = policy._known_free_path((0, 0), (2, 0), Action.RIGHT)
    first_arrays = policy._route_bfs_direction_cache[Action.RIGHT]
    second_path = policy._known_free_path((0, 0), (2, 0), Action.RIGHT)
    second_arrays = policy._route_bfs_direction_cache[Action.RIGHT]

    assert first_path == second_path == [(0, 0), (1, 0), (2, 0)]
    assert first_arrays[0] is second_arrays[0]
    assert first_arrays[1] is second_arrays[1]
