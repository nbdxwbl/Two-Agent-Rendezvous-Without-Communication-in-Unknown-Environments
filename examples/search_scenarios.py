"""Search saved scenarios by map, seed, or initial-condition constraints.

Run this file from PyCharm after at least one scenario has been created.
Edit the filters below. Leave a filter as None to ignore that condition.
"""

from pathlib import Path

from experiments.scenario_manager import ScenarioManager


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIRECTORY = PROJECT_ROOT / "configs" / "scenarios"

# Example: find all scenarios created from one Moving AI map.
MAP_SOURCE_FILTER = "movingai"
MAP_ID_FILTER = "maze512-1-6"

# Set True only after manually moving/deleting scenario files.
REFRESH_INDEX = False

# Optional filters.
CONNECTIVITY_FILTER = 4
REQUIRE_DISTINCT_FILTER = True
REQUIRE_SAME_COMPONENT_FILTER = True

# Use one of these, not both.
START_SEED_FILTER = None
START_SEED_RANGE_FILTER = None
# Example:
# START_SEED_RANGE_FILTER = (2026, 2035)


def main() -> None:
    manager = ScenarioManager(SCENARIO_DIRECTORY)

    # Normal searches use the cached index. Refresh only after manual file edits.
    if REFRESH_INDEX:
        manager.rebuild_index()

    records = manager.find_scenario_records(
        map_source=MAP_SOURCE_FILTER,
        map_id=MAP_ID_FILTER,
        connectivity=CONNECTIVITY_FILTER,
        require_distinct_starts=REQUIRE_DISTINCT_FILTER,
        require_same_component=REQUIRE_SAME_COMPONENT_FILTER,
        start_seed=START_SEED_FILTER,
        start_seed_range=START_SEED_RANGE_FILTER,
    )

    print(f"\nFound {len(records)} matching scenario(s).\n")

    for index, record in enumerate(records, start=1):
        print(f"[{index}] {record['scenario_id']}")
        print(f"    Map: {record['map_source']} / {record['map_id']}")
        print(f"    Start seed: {record['start_seed']}")
        print(f"    Agent A: {tuple(record['agent_a_start'])}")
        print(f"    Agent B: {tuple(record['agent_b_start'])}")
        print(f"    Connectivity: {record['connectivity']}")
        print(f"    Same component: {record['require_same_component']}")
        print(f"    File: {record['relative_path']}")
        print()

    print(f"CSV index: {manager.index_csv_path}")
    print(f"JSON index: {manager.index_json_path}")


if __name__ == "__main__":
    main()
