import csv
import json
from pathlib import Path

import pytest

from experiments.scenario_manager import ScenarioManager
from maps.grid_map import GridMap
from maps.map_generator import generate_empty_map
from maps.map_loader import load_movingai_map


def make_scenario(manager, grid_map, scenario_id, *, map_id="maze512-1-6", seed=2026,
                  a=(0, 0), b=(4, 4), source="movingai",
                  same_component=True, distinct=True):
    scenario = manager.create_scenario(
        grid_map,
        scenario_id=scenario_id,
        map_id=map_id,
        map_source=source,
        start_seed=seed,
        agent_a_start=a,
        agent_b_start=b,
        require_same_component=same_component,
        require_distinct_starts=distinct,
        connectivity=4,
    )
    return manager.save_scenario(scenario)


def test_descriptive_path_and_map_folder_structure(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)

    path = make_scenario(manager, grid_map, "SCN_001", seed=2026)

    assert path.is_file()
    assert path.parent.name == "maze512-1-6"
    assert path.parent.parent.name == "movingai"
    assert "4conn" in path.name
    assert "distinct" in path.name
    assert "samecomp" in path.name
    assert "noseed" in path.name  # Manual coordinates mean no sampling seed is recorded.
    assert "SCN_001" in path.name


def test_automatic_next_scenario_id(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)

    assert manager.next_scenario_id() == "SCN_001"
    make_scenario(manager, grid_map, "SCN_001")
    assert manager.next_scenario_id() == "SCN_002"
    make_scenario(manager, grid_map, "SCN_003")
    assert manager.next_scenario_id() == "SCN_002"


def test_indexes_are_created_and_csv_is_excel_readable(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)
    make_scenario(manager, grid_map, "SCN_001")

    assert manager.index_json_path.is_file()
    assert manager.index_csv_path.is_file()

    payload = json.loads(manager.index_json_path.read_text(encoding="utf-8"))
    assert payload["scenario_count"] == 1
    assert payload["scenarios"][0]["scenario_id"] == "SCN_001"

    with manager.index_csv_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["map_id"] == "maze512-1-6"
    assert rows[0]["agent_a_start"] == "[0, 0]"


def test_find_all_scenarios_for_one_map(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)

    make_scenario(manager, grid_map, "SCN_001", seed=2026, a=(0, 0), b=(4, 4))
    make_scenario(manager, grid_map, "SCN_002", seed=2027, a=(1, 0), b=(4, 3))
    make_scenario(manager, grid_map, "SCN_003", seed=2028, a=(0, 1), b=(3, 4))
    make_scenario(manager, grid_map, "SCN_004", map_id="another-map", seed=2029)

    found = manager.find_scenarios(map_id="maze512-1-6")
    assert {item.scenario_id for item in found} == {"SCN_001", "SCN_002", "SCN_003"}
    assert len({(item.agent_a_start, item.agent_b_start) for item in found}) == 3


def test_search_combines_filters_and_returns_relative_paths(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)

    # Randomly sampled starts retain their start_seed in the scenario record.
    for scenario_id, seed in (("SCN_001", 2026), ("SCN_002", 2027)):
        scenario = manager.create_scenario(
            grid_map,
            scenario_id=scenario_id,
            map_id="maze512-1-6",
            map_source="movingai",
            start_seed=seed,
            require_same_component=True,
            require_distinct_starts=True,
            connectivity=4,
        )
        manager.save_scenario(scenario)

    scenario = manager.create_scenario(
        grid_map,
        scenario_id="SCN_003",
        map_id="maze512-1-6",
        map_source="movingai",
        start_seed=2030,
        require_same_component=False,
        require_distinct_starts=True,
        connectivity=4,
    )
    manager.save_scenario(scenario)

    found = manager.find_scenario_records(
        map_id="maze512-1-6",
        map_source="movingai",
        require_same_component=True,
        start_seed_range=(2026, 2028),
    )

    assert {item["scenario_id"] for item in found} == {"SCN_001", "SCN_002"}
    assert all(item["relative_path"].endswith(".json") for item in found)


def test_load_by_id_after_organized_save(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)
    make_scenario(manager, grid_map, "SCN_001")

    loaded = manager.load_scenario("SCN_001", grid_map)
    assert loaded.scenario_id == "SCN_001"
    assert loaded.agent_a_start == (0, 0)


def test_legacy_flat_scenario_migration(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)
    scenario = manager.create_scenario(
        grid_map,
        scenario_id="SCN_007",
        map_id="old-map",
        map_source="movingai",
        agent_a_start=(0, 0),
        agent_b_start=(4, 4),
    )

    legacy = manager.scenario_directory / "SCN_007.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(json.dumps(scenario.to_dict(), indent=2), encoding="utf-8")

    migrated = manager.migrate_legacy_scenarios()

    assert len(migrated) == 1
    assert not legacy.exists()
    assert migrated[0].is_file()
    assert manager.load_scenario("SCN_007", grid_map) == scenario
    assert len(manager.find_scenarios(map_id="old-map")) == 1


def test_delete_updates_both_indexes(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)
    path = make_scenario(manager, grid_map, "SCN_001")

    deleted = manager.delete_scenario("SCN_001")

    assert deleted == path
    assert not path.exists()
    payload = json.loads(manager.index_json_path.read_text(encoding="utf-8"))
    assert payload["scenario_count"] == 0
    assert manager.find_scenarios(map_id="maze512-1-6") == []


def test_duplicate_scenario_id_is_protected(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)
    make_scenario(manager, grid_map, "SCN_001")

    with pytest.raises(FileExistsError):
        make_scenario(manager, grid_map, "SCN_001", seed=2027)


def test_rebuild_index_recovers_after_external_file_removal(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)
    path = make_scenario(manager, grid_map, "SCN_001")

    path.unlink()
    manager.rebuild_index()

    payload = json.loads(manager.index_json_path.read_text(encoding="utf-8"))
    assert payload["scenario_count"] == 0


def test_filename_uses_manual_seed_label_when_positions_are_manual(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    grid_map = generate_empty_map(5, 5)
    path = make_scenario(manager, grid_map, "SCN_MANUAL", seed=2026)

    # The test helper supplies manual coordinates; the true sampling seed is null.
    assert "noseed" in path.name
