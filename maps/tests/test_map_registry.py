from pathlib import Path

from maps import MapRegistry
from maps.map_loader import load_movingai_map


MAPS_ROOT = Path(__file__).resolve().parents[1]


def test_registry_lists_nine_active_maps():
    registry = MapRegistry(MAPS_ROOT / "map_registry.json")
    active = registry.list_maps(active_only=True)
    assert len(active) == 9
    assert {item["width"] for item in active} == {32, 48, 64}


def test_all_active_maps_are_connected_and_hash_valid():
    registry = MapRegistry(MAPS_ROOT / "map_registry.json")
    for item in registry.list_maps(active_only=True):
        grid_map = registry.load(item["map_id"])
        assert len(grid_map.connected_components(4)) == 1
        assert grid_map.width == item["width"]
        assert grid_map.height == item["height"]


def test_512_maps_are_archived_not_active():
    registry = MapRegistry(MAPS_ROOT / "map_registry.json")
    archived = registry.list_maps(active_only=False)
    refs = [item for item in archived if not item["active"]]
    assert len(refs) == 3
    assert all(item["width"] == 512 and item["height"] == 512 for item in refs)


def test_all_simple_test_maps_load():
    base = MAPS_ROOT / "benchmarks" / "simple_test_maps" / "maps"
    files = list(base.rglob("*.map"))
    assert len(files) == 14
    for path in files:
        grid_map = load_movingai_map(path)
        assert grid_map.width > 0 and grid_map.height > 0
