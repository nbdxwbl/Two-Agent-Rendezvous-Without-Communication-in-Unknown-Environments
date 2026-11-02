"""Create or reuse a fixed experiment scenario.

Run directly from PyCharm. The demo creates a descriptive JSON filename,
stores the scenario under map_source/map_id, refreshes the JSON/CSV indexes,
and saves a PNG map preview with Agent A and Agent B marked.
"""

from __future__ import annotations

from pathlib import Path

from experiments.scenario_manager import ScenarioManager
from maps.map_generator import generate_random_map
from maps.map_loader import load_movingai_map, save_movingai_map
from visualization.map_visualizer import save_map_preview


PROJECT_ROOT = Path(__file__).resolve().parents[1]

# -------------------- Map selection --------------------
# Options: "simple_test", "movingai", "generated"
MAP_SOURCE = "movingai"

SIMPLE_TEST_CATEGORY = "02_rendezvous"
SIMPLE_TEST_MAP_NAME = "cross_intersection_w7_h7.map"

MOVINGAI_CATEGORY = "maze-map"
MOVINGAI_MAP_NAME = "maze512-1-6.map"
MOVINGAI_SYMBOL_MAPPING = None

GENERATED_WIDTH = 20
GENERATED_HEIGHT = 15
GENERATED_OBSTACLE_RATIO = 0.20
MAP_SEED = 42
GENERATED_ENSURE_CONNECTED = True

# -------------------- Scenario selection --------------------
# None means automatically assign the next unused ID (SCN_001, SCN_002, ...).
SCENARIO_ID = None

START_SEED = 2026
REQUIRE_DISTINCT_STARTS = True
REQUIRE_SAME_COMPONENT = True
CONNECTIVITY = 4

# False: create a new scenario.
# True: load the saved scenario identified by SCENARIO_ID.
REUSE_EXISTING_SCENARIO = False

# Set both coordinates to tuples for manual starts.
# Leave both as None to generate random legal starts.
MANUAL_AGENT_A_START = None
MANUAL_AGENT_B_START = None

SCENARIO_DIRECTORY = PROJECT_ROOT / "configs" / "scenarios"
PREVIEW_DIRECTORY = PROJECT_ROOT / "results" / "figures"


def load_selected_map():
    """Load the configured map and return (GridMap, map_id, map_path, map_seed)."""
    if MAP_SOURCE == "simple_test":
        map_path = (
            PROJECT_ROOT
            / "maps"
            / "benchmarks"
            / "simple_test_maps"
            / "maps"
            / SIMPLE_TEST_CATEGORY
            / SIMPLE_TEST_MAP_NAME
        )
        return load_movingai_map(map_path), map_path.stem, map_path, None

    if MAP_SOURCE == "movingai":

        movingai_root = (
                PROJECT_ROOT
                / "maps"
                / "benchmarks"
                / "movingai"
        )

        # Search recursively by filename
        matches = list(
            movingai_root.rglob(MOVINGAI_MAP_NAME)
        )

        if not matches:
            raise FileNotFoundError(
                f"Cannot find map: {MOVINGAI_MAP_NAME}\n"
                f"Search directory: {movingai_root}"
            )

        if len(matches) > 1:
            raise ValueError(
                f"Found multiple maps named {MOVINGAI_MAP_NAME}:\n"
                + "\n".join(str(p) for p in matches)
            )

        map_path = matches[0]

        print(f"Found map: {map_path}")

        grid_map = load_movingai_map(
            map_path,
            symbol_mapping=MOVINGAI_SYMBOL_MAPPING,
        )

        return grid_map, map_path.stem, map_path, None

    if MAP_SOURCE == "generated":
        grid_map = generate_random_map(
            width=GENERATED_WIDTH,
            height=GENERATED_HEIGHT,
            obstacle_ratio=GENERATED_OBSTACLE_RATIO,
            seed=MAP_SEED,
            ensure_connected=GENERATED_ENSURE_CONNECTED,
            connectivity=CONNECTIVITY,
            min_free_cells=2,
            name=f"generated_{GENERATED_WIDTH}x{GENERATED_HEIGHT}",
        )
        map_id = f"generated_{GENERATED_WIDTH}x{GENERATED_HEIGHT}_seed{MAP_SEED}"
        map_path = PROJECT_ROOT / "maps" / "generated" / f"{map_id}.map"
        save_movingai_map(grid_map, map_path)
        return grid_map, map_id, map_path, MAP_SEED

    raise ValueError("MAP_SOURCE must be simple_test, movingai, or generated.")


def main() -> None:
    grid_map, map_id, map_path, map_seed = load_selected_map()
    manager = ScenarioManager(SCENARIO_DIRECTORY)

    # Migrate scenarios created by the earlier flat-file version, if any.
    migrated = manager.migrate_legacy_scenarios()
    if migrated:
        print(f"Migrated {len(migrated)} legacy scenario file(s).")

    selected_scenario_id = SCENARIO_ID
    if REUSE_EXISTING_SCENARIO:
        if not selected_scenario_id:
            raise ValueError(
                "Set SCENARIO_ID to an existing ID when REUSE_EXISTING_SCENARIO=True."
            )
        scenario = manager.load_scenario(
            selected_scenario_id,
            grid_map,
            verify_map_fingerprint=True,
        )
        print(f"Loaded existing scenario: {selected_scenario_id}")
    else:
        if not selected_scenario_id:
            selected_scenario_id = manager.next_scenario_id()

        scenario = manager.create_scenario(
            grid_map,
            scenario_id=selected_scenario_id,
            map_id=map_id,
            map_source=MAP_SOURCE,
            map_path=map_path,
            start_seed=START_SEED,
            map_seed=map_seed,
            require_distinct_starts=REQUIRE_DISTINCT_STARTS,
            require_same_component=REQUIRE_SAME_COMPONENT,
            connectivity=CONNECTIVITY,
            agent_a_start=MANUAL_AGENT_A_START,
            agent_b_start=MANUAL_AGENT_B_START,
            notes="Fixed initial conditions shared by all algorithms in this comparison.",
        )
        saved_scenario_path = manager.save_scenario(scenario)
        print(f"Created scenario: {selected_scenario_id}")
        print(f"Scenario JSON: {saved_scenario_path}")

    print("\n========== FIXED EXPERIMENT SCENARIO ==========")
    print(f"Scenario ID: {scenario.scenario_id}")
    print(f"Map ID: {scenario.map_id}")
    print(f"Map source: {scenario.map_source}")
    print(f"Map dimensions: {scenario.map_width} x {scenario.map_height}")
    print(f"Map fingerprint: {scenario.map_fingerprint}")
    print(f"Start seed: {scenario.start_seed}")
    print(f"Agent A start: {scenario.agent_a_start}")
    print(f"Agent B start: {scenario.agent_b_start}")
    print(f"Connectivity: {scenario.connectivity}")
    print(f"Distinct starts required: {scenario.require_distinct_starts}")
    print(f"Same component required: {scenario.require_same_component}")
    print(f"Sampling policy: {scenario.sampling_policy}")

    preview_path = PREVIEW_DIRECTORY / f"{scenario.scenario_id}_preview.png"
    save_map_preview(
        grid_map,
        preview_path,
        positions={
            "Agent A": scenario.agent_a_start,
            "Agent B": scenario.agent_b_start,
        },
        title=f"{scenario.scenario_id} | {scenario.map_id}",
    )
    print(f"Map preview: {preview_path}")
    print(f"JSON index: {manager.index_json_path}")
    print(f"CSV index: {manager.index_csv_path}")


if __name__ == "__main__":
    main()
