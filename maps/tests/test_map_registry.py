from pathlib import Path

from maps import MapRegistry
from maps.map_loader import load_movingai_map


MAPS_ROOT = Path(__file__).resolve().parents[1]


def test_registry_lists_curated_and_original_source_maps():
    registry = MapRegistry(MAPS_ROOT / "map_registry.json")
    active = registry.list_maps(active_only=True)
    assert len(active) == 179
    assert sum(item["status"] == "curated_active" for item in active) == 9
    assert sum(item["status"] == "source_active" for item in active) == 170
    assert {item["category"] for item in active} == {"maze", "random", "rooms"}


def test_original_source_map_counts_and_dimensions():
    registry = MapRegistry(MAPS_ROOT / "map_registry.json")
    source_maps = [item for item in registry.list_maps(active_only=True) if item["status"] == "source_active"]
    counts = {
        category: sum(item["category"] == category for item in source_maps)
        for category in ("maze", "random", "rooms")
    }
    assert counts == {"maze": 60, "random": 70, "rooms": 40}
    assert all(item["width"] == 512 and item["height"] == 512 for item in source_maps)


def test_all_active_maps_are_hash_valid_and_dimensions_match():
    registry = MapRegistry(MAPS_ROOT / "map_registry.json")
    for item in registry.list_maps(active_only=True):
        grid_map = registry.load(item["map_id"])
        assert grid_map.width == item["width"]
        assert grid_map.height == item["height"]


def test_curated_small_maps_are_four_connected():
    registry = MapRegistry(MAPS_ROOT / "map_registry.json")
    curated = [item for item in registry.list_maps(active_only=True) if item["status"] == "curated_active"]
    for item in curated:
        grid_map = registry.load(item["map_id"])
        assert len(grid_map.connected_components(4)) == 1


def test_512_maps_are_active_sources_or_archived_references():
    registry = MapRegistry(MAPS_ROOT / "map_registry.json")
    all_maps = registry.list_maps(active_only=False)
    active_sources = [item for item in all_maps if item.get("status") == "source_active"]
    archived = [item for item in all_maps if not item["active"]]
    assert len(active_sources) == 170
    assert len(archived) == 3
    assert all(item["width"] == 512 and item["height"] == 512 for item in archived)


def test_all_simple_test_maps_load():
    base = MAPS_ROOT / "benchmarks" / "simple_test_maps" / "maps"
    files = list(base.rglob("*.map"))
    assert len(files) == 14
    for path in files:
        grid_map = load_movingai_map(path)
        assert grid_map.width > 0 and grid_map.height > 0
