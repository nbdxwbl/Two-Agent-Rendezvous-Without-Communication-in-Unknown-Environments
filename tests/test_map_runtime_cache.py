import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from algorithms.wait import WaitPolicy
from experiments.scenario_manager import calculate_map_fingerprint
from maps.grid_map import GridMap
from maps.map_loader import save_movingai_map
from maps.map_registry import MapRegistry
from simulation.position_validator import sample_start_positions
from simulation.simulator import Simulator


def _freeze_grid_map(grid_map: GridMap) -> GridMap:
    payload = grid_map.grid.tobytes(order="C")
    grid_map.grid = np.frombuffer(payload, dtype=np.uint8).reshape(
        grid_map.height, grid_map.width
    )
    return grid_map


def _write_registry(tmp_path: Path, grid: np.ndarray) -> tuple[Path, Path]:
    maps_dir = tmp_path / "maps"
    maps_dir.mkdir(parents=True)
    map_path = save_movingai_map(GridMap(grid), maps_dir / "tiny.map")
    registry_path = tmp_path / "map_registry.json"
    payload = {
        "maps": [{
            "map_id": "tiny",
            "path": "maps/tiny.map",
            "width": int(grid.shape[1]),
            "height": int(grid.shape[0]),
            "map_sha256": hashlib.sha256(map_path.read_bytes()).hexdigest(),
            "active": True,
        }]
    }
    registry_path.write_text(json.dumps(payload), encoding="utf-8")
    return registry_path, map_path


def test_registry_reuses_read_only_map_but_default_load_returns_independent_copy(tmp_path):
    registry_path, _ = _write_registry(
        tmp_path,
        np.array([[0, 0, 1], [1, 0, 0]], dtype=np.uint8),
    )
    registry = MapRegistry(registry_path)

    shared_a = registry.load("tiny", copy=False)
    shared_b = registry.load("tiny", copy=False)
    assert shared_a is shared_b
    assert not shared_a.grid.flags.writeable
    with pytest.raises(ValueError):
        shared_a.grid.setflags(write=True)

    independent_a = registry.load("tiny")
    independent_b = registry.load("tiny")
    assert independent_a is not independent_b
    assert independent_a.grid.flags.writeable
    assert not np.shares_memory(independent_a.grid, shared_a.grid)

    independent_a.grid[0, 0] = 1
    assert shared_a.grid[0, 0] == 0
    assert independent_b.grid[0, 0] == 0


def test_registry_invalidates_cache_and_rechecks_hash_after_file_change(tmp_path):
    registry_path, map_path = _write_registry(
        tmp_path,
        np.array([[0, 0], [0, 1]], dtype=np.uint8),
    )
    registry = MapRegistry(registry_path)
    original = registry.load("tiny", copy=False)

    # Same dimensions, different contents: the filesystem signature changes.
    save_movingai_map(
        GridMap(np.array([[0, 1], [0, 1]], dtype=np.uint8)),
        map_path,
    )
    with pytest.raises(ValueError, match="checksum mismatch"):
        registry.load("tiny", verify_hash=True, copy=False)

    refreshed = registry.load("tiny", verify_hash=False, copy=False)
    assert refreshed is not original
    assert refreshed.grid.tolist() == [[0, 1], [0, 1]]


def test_read_only_component_cache_preserves_bfs_order_and_connectivity():
    raw = np.array([
        [0, 1, 0],
        [1, 0, 1],
        [0, 1, 0],
    ], dtype=np.uint8)
    mutable = GridMap(raw)
    expected_4 = mutable.connected_components(4)
    expected_8 = mutable.connected_components(8)

    readonly = _freeze_grid_map(GridMap(raw))
    groups_4 = readonly.connected_component_index_groups(4)
    groups_8 = readonly.connected_component_index_groups(8)

    assert groups_4 is readonly.connected_component_index_groups(4)
    assert groups_8 is readonly.connected_component_index_groups(8)
    with pytest.raises(ValueError):
        groups_4[0].setflags(write=True)
    with pytest.raises(ValueError):
        readonly._component_cache[4][1].setflags(write=True)
    assert [
        [(int(index % readonly.width), int(index // readonly.width)) for index in group]
        for group in groups_4
    ] == expected_4
    assert [
        [(int(index % readonly.width), int(index // readonly.width)) for index in group]
        for group in groups_8
    ] == expected_8
    assert readonly.are_connected((0, 0), (1, 1), 4) is False
    assert readonly.are_connected((0, 0), (1, 1), 8) is True
    assert readonly.component_info((1, 1), 4)[1] == 1

    # Public list results remain caller-owned and cannot corrupt the cache.
    public = readonly.connected_components(4)
    public[0].clear()
    assert len(readonly.connected_components(4)[0]) == 1


def test_mutable_map_connectivity_does_not_use_stale_component_cache():
    grid = GridMap(np.array([[0, 1, 0]], dtype=np.uint8))
    assert not grid.are_connected((0, 0), (2, 0), 4)
    grid.grid[0, 1] = 0
    assert grid.are_connected((0, 0), (2, 0), 4)


def test_seeded_component_sampling_matches_mutable_and_read_only_maps():
    raw = np.array([
        [0, 0, 1, 0, 0],
        [0, 1, 1, 0, 1],
        [0, 0, 1, 0, 0],
    ], dtype=np.uint8)
    mutable = GridMap(raw)
    readonly = _freeze_grid_map(GridMap(raw))

    def legacy_sample(grid_map, seed):
        # Exact pre-cache implementation: component order comes from BFS,
        # then NumPy samples indices from that ordered component.
        rng = np.random.default_rng(seed)
        components = grid_map.connected_components(4)
        eligible = [component for component in components if len(component) >= 2]
        component_index = int(rng.integers(0, len(eligible)))
        candidates = eligible[component_index]
        indices = rng.choice(len(candidates), size=2, replace=False)
        return [tuple(candidates[int(index)]) for index in indices]

    for seed in (0, 1, 17, 2026, 65535):
        expected = legacy_sample(mutable, seed)
        assert sample_start_positions(
            mutable, seed=seed, require_same_component=True
        ) == expected
        assert sample_start_positions(
            readonly, seed=seed, require_same_component=True
        ) == expected


def test_simulator_copies_mutable_map_once_and_reuses_read_only_grid(tmp_path):
    raw = np.zeros((4, 5), dtype=np.uint8)
    mutable = GridMap(raw)
    simulator = Simulator(
        mutable, (0, 0), (4, 3), WaitPolicy(), WaitPolicy(), max_steps=0
    )
    assert not np.shares_memory(simulator.grid_map.grid, mutable.grid)
    assert not simulator.grid_map.grid.flags.writeable
    mutable.grid[0, 0] = 1
    assert simulator.grid_map.grid[0, 0] == 0

    readonly = GridMap(raw)
    readonly.grid.setflags(write=False)
    readonly_simulator = Simulator(
        readonly, (0, 0), (4, 3), WaitPolicy(), WaitPolicy(), max_steps=0
    )
    assert not np.shares_memory(readonly_simulator.grid_map.grid, readonly.grid)
    readonly.grid.setflags(write=True)
    readonly.grid[0, 0] = 1
    assert readonly_simulator.grid_map.grid[0, 0] == 0

    registry_path, _ = _write_registry(tmp_path / "immutable", raw)
    registry_map = MapRegistry(registry_path).load("tiny", copy=False)
    shared_simulator = Simulator(
        registry_map, (0, 0), (4, 3), WaitPolicy(), WaitPolicy(), max_steps=0
    )
    assert np.shares_memory(shared_simulator.grid_map.grid, registry_map.grid)
    assert shared_simulator.grid_map is not registry_map
    assert shared_simulator.grid_map.metadata is not registry_map.metadata


def test_read_only_grid_fingerprint_is_cached_and_matches_reference():
    grid = _freeze_grid_map(GridMap(np.array([[0, 1, 0], [0, 0, 1]], dtype=np.uint8)))
    first = grid.fingerprint
    assert first == calculate_map_fingerprint(grid)
    assert grid._fingerprint_cache == first
    assert grid.fingerprint is first


def test_registry_cache_is_lru_bounded_for_many_large_maps(tmp_path):
    maps_dir = tmp_path / "maps"
    maps_dir.mkdir()
    entries = []
    for index in range(7):
        path = save_movingai_map(
            GridMap(np.array([[0, index % 2], [0, 0]], dtype=np.uint8)),
            maps_dir / f"map_{index}.map",
        )
        entries.append({
            "map_id": f"m{index}",
            "path": f"maps/map_{index}.map",
            "width": 2,
            "height": 2,
            "map_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "active": True,
        })
    registry_path = tmp_path / "map_registry.json"
    registry_path.write_text(json.dumps({"maps": entries}), encoding="utf-8")
    registry = MapRegistry(registry_path)

    for index in range(7):
        registry.load(f"m{index}", copy=False)
    assert len(registry._cache) == registry.MAX_CACHED_MAPS == 4
    assert list(registry._cache) == ["m3", "m4", "m5", "m6"]
