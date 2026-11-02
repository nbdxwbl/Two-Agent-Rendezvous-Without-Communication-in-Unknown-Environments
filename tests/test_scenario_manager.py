import json

import pytest

from experiments.scenario_manager import (
    ExperimentScenario,
    ScenarioManager,
    calculate_map_fingerprint,
)
from maps.grid_map import GridMap
from maps.map_generator import generate_empty_map
from maps.map_loader import load_movingai_map


def test_scenario_create_save_load_roundtrip(tmp_path):
    grid_map = generate_empty_map(8, 6)
    manager = ScenarioManager(tmp_path / "scenarios")

    scenario = manager.create_scenario(
        grid_map,
        scenario_id="SCN_001",
        map_id="open_8x6",
        map_source="generated",
        start_seed=2026,
        map_seed=42,
        require_distinct_starts=True,
        require_same_component=True,
    )
    saved_path = manager.save_scenario(scenario)

    loaded = manager.load_scenario("SCN_001", grid_map)

    assert saved_path.is_file()
    assert loaded == scenario
    assert loaded.agent_a_start != loaded.agent_b_start
    assert grid_map.are_connected(
        loaded.agent_a_start,
        loaded.agent_b_start,
        connectivity=4,
    )


def test_same_seed_creates_same_initial_positions(tmp_path):
    grid_map = generate_empty_map(10, 10)
    manager = ScenarioManager(tmp_path)

    first = manager.create_scenario(
        grid_map,
        scenario_id="SCN_A",
        map_id="M001",
        map_source="generated",
        start_seed=123,
    )
    second = manager.create_scenario(
        grid_map,
        scenario_id="SCN_B",
        map_id="generated",
        map_source="generated",
        start_seed=123,
    )

    assert first.agent_a_start == second.agent_a_start
    assert first.agent_b_start == second.agent_b_start


def test_manual_positions_are_stored_exactly(tmp_path):
    grid_map = generate_empty_map(5, 5)
    manager = ScenarioManager(tmp_path)

    scenario = manager.create_scenario(
        grid_map,
        scenario_id="MANUAL_01",
        map_id="M001",
        map_source="simple_test",
        agent_a_start=(0, 0),
        agent_b_start=(4, 4),
    )

    assert scenario.agent_a_start == (0, 0)
    assert scenario.agent_b_start == (4, 4)
    assert scenario.start_seed is None
    assert scenario.sampling_policy == "manual_positions"


def test_rejects_duplicate_starts_when_required(tmp_path):
    grid_map = generate_empty_map(5, 5)
    manager = ScenarioManager(tmp_path)

    with pytest.raises(ValueError, match="identical"):
        manager.create_scenario(
            grid_map,
            scenario_id="BAD_DUPLICATE",
            map_id="M001",
            map_source="simple_test",
            agent_a_start=(2, 2),
            agent_b_start=(2, 2),
            require_distinct_starts=True,
        )


def test_rejects_disconnected_manual_starts_when_required(tmp_path):
    map_path = tmp_path / "two_rooms.map"
    map_path.write_text(
        "type octile\nheight 3\nwidth 5\nmap\n..@..\n..@..\n..@..\n",
        encoding="ascii",
    )
    grid_map = load_movingai_map(map_path)
    manager = ScenarioManager(tmp_path / "scenarios")

    with pytest.raises(ValueError, match="not connected"):
        manager.create_scenario(
            grid_map,
            scenario_id="BAD_COMPONENTS",
            map_id="two_rooms",
            map_source="simple_test",
            agent_a_start=(0, 1),
            agent_b_start=(4, 1),
            require_same_component=True,
        )


def test_load_rejects_different_map_fingerprint(tmp_path):
    manager = ScenarioManager(tmp_path / "scenarios")
    original = generate_empty_map(5, 5)
    scenario = manager.create_scenario(
        original,
        scenario_id="SCN_HASH",
        map_id="M001",
        map_source="generated",
        agent_a_start=(0, 0),
        agent_b_start=(4, 4),
    )
    manager.save_scenario(scenario)

    changed = generate_empty_map(5, 5)
    changed.grid[2, 2] = 1

    with pytest.raises(ValueError, match="fingerprint mismatch"):
        manager.load_scenario("SCN_HASH", changed)


def test_save_does_not_overwrite_existing_scenario_by_default(tmp_path):
    grid_map = generate_empty_map(5, 5)
    manager = ScenarioManager(tmp_path)
    scenario = manager.create_scenario(
        grid_map,
        scenario_id="SCN_SAFE",
        map_id="M001",
        map_source="generated",
        agent_a_start=(0, 0),
        agent_b_start=(4, 4),
    )
    manager.save_scenario(scenario)

    with pytest.raises(FileExistsError):
        manager.save_scenario(scenario)


def test_json_is_human_readable_and_contains_fixed_coordinates(tmp_path):
    grid_map = generate_empty_map(5, 5)
    manager = ScenarioManager(tmp_path)
    scenario = manager.create_scenario(
        grid_map,
        scenario_id="SCN_JSON",
        map_id="M001",
        map_source="generated",
        agent_a_start=(1, 2),
        agent_b_start=(4, 3),
    )
    path = manager.save_scenario(scenario)
    data = json.loads(path.read_text(encoding="utf-8"))

    assert data["agent_a_start"] == [1, 2]
    assert data["agent_b_start"] == [4, 3]
    assert data["scenario_id"] == "SCN_JSON"
    assert data["map_fingerprint"] == calculate_map_fingerprint(grid_map)


def test_scenario_rejects_invalid_id(tmp_path):
    grid_map = generate_empty_map(5, 5)
    manager = ScenarioManager(tmp_path)

    with pytest.raises(ValueError, match="scenario_id"):
        manager.create_scenario(
            grid_map,
            scenario_id="../bad",
            map_id="M001",
            map_source="generated",
            agent_a_start=(0, 0),
            agent_b_start=(4, 4),
        )
