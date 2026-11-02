"""Manual demonstration for Stage 1: map loading, generation, and start checks.

Run from the project root:
    python -m examples.map_stage_demo

Edit the configuration section below to switch between a simple test map,
a Moving AI map, or a generated random map.
"""

from __future__ import annotations

from pathlib import Path

from maps.map_generator import generate_random_map
from maps.map_loader import load_movingai_map
from maps.generated_map_manager import save_generated_map
from simulation.position_validator import (
    sample_start_positions,
    validate_start_positions,
)
from visualization.map_visualizer import save_map_preview


PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Choose: "simple_test", "movingai", or "generated".
MAP_SOURCE = "simple_test"

# Used when MAP_SOURCE == "simple_test".
MAP_CATEGORY = "02_rendezvous"
MAP_NAME = "cross_intersection_w7_h7.map"

# Used when MAP_SOURCE == "movingai".
# Set these to the category folder and exact .map filename you downloaded.
MOVINGAI_CATEGORY = "random"
MOVINGAI_MAP_NAME = "replace_with_your_movingai_map.map"

# Special terrain must be assigned deliberately if present in the map.
# Example only: {"S": 0, "W": 1} means swamp is treated as free and water blocked.
MOVINGAI_SYMBOL_MAPPING = None

# Used when MAP_SOURCE == "generated".
GENERATED_WIDTH = 20
GENERATED_HEIGHT = 15
GENERATED_OBSTACLE_RATIO = 0.20
GENERATED_SEED = 42
GENERATED_ENSURE_CONNECTED = True

# Initial-position validation settings.
RANDOM_STARTS = True
START_SEED = 2026
REQUIRE_DISTINCT_STARTS = True
REQUIRE_SAME_COMPONENT = True
CONNECTIVITY = 4

# Used only when RANDOM_STARTS = False.
MANUAL_START_A = (1, 1)
MANUAL_START_B = (5, 5)


def load_selected_map():
    """Load the selected map source or generate a new map."""
    if MAP_SOURCE == "simple_test":
        map_path = (
            PROJECT_ROOT
            / "maps"
            / "benchmarks"
            / "simple_test_maps"
            / "maps"
            / MAP_CATEGORY
            / MAP_NAME
        )
        return load_movingai_map(map_path)

    if MAP_SOURCE == "movingai":
        map_path = (
            PROJECT_ROOT
            / "maps"
            / "benchmarks"
            / "movingai"
            / MOVINGAI_CATEGORY
            / MOVINGAI_MAP_NAME
        )
        return load_movingai_map(
            map_path,
            symbol_mapping=MOVINGAI_SYMBOL_MAPPING,
        )

    if MAP_SOURCE == "generated":
        conditions = {
            "generator": "generate_random_map",
            "width": GENERATED_WIDTH,
            "height": GENERATED_HEIGHT,
            "obstacle_ratio": GENERATED_OBSTACLE_RATIO,
            "seed": GENERATED_SEED,
            "ensure_connected": GENERATED_ENSURE_CONNECTED,
            "connectivity": CONNECTIVITY,
            "min_free_cells": 2,
            "max_attempts": 500,
        }
        grid_map = generate_random_map(
            width=GENERATED_WIDTH,
            height=GENERATED_HEIGHT,
            obstacle_ratio=GENERATED_OBSTACLE_RATIO,
            seed=GENERATED_SEED,
            ensure_connected=GENERATED_ENSURE_CONNECTED,
            connectivity=CONNECTIVITY,
            min_free_cells=2,
            name="stage1_random_demo",
        )
        generated_path, generated_map_id = save_generated_map(
            grid_map,
            PROJECT_ROOT / "maps" / "generated",
            map_name="stage1_random_demo",
            generation_conditions=conditions,
        )
        print(f"Generated map saved/reused: {generated_map_id} -> {generated_path}")
        return grid_map

    raise ValueError(
        "MAP_SOURCE must be 'simple_test', 'movingai', or 'generated'."
    )


def main() -> None:
    grid_map = load_selected_map()

    print("\n========== MAP INFORMATION ==========")
    print(f"Source: {MAP_SOURCE}")
    print(f"Dimensions: {grid_map.width} x {grid_map.height}")
    print(f"Free cells: {grid_map.free_cell_count}")
    print(f"Blocked cells: {grid_map.blocked_cell_count}")
    print(f"Obstacle ratio: {grid_map.summary()['obstacle_ratio']:.3f}")
    print(
        "4-connected components: "
        f"{len(grid_map.connected_components(connectivity=4))}"
    )

    if RANDOM_STARTS:
        start_a, start_b = sample_start_positions(
            grid_map,
            count=2,
            seed=START_SEED,
            require_distinct=REQUIRE_DISTINCT_STARTS,
            require_same_component=REQUIRE_SAME_COMPONENT,
            connectivity=CONNECTIVITY,
        )
    else:
        start_a, start_b = MANUAL_START_A, MANUAL_START_B

    validate_start_positions(
        grid_map,
        start_a,
        start_b,
        require_distinct=REQUIRE_DISTINCT_STARTS,
        require_same_component=REQUIRE_SAME_COMPONENT,
        connectivity=CONNECTIVITY,
    )

    print("\n========== START POSITION CHECK ==========")
    print(f"Agent A start: {start_a}")
    print(f"Agent B start: {start_b}")
    print("Result: both positions are valid under the selected constraints.")

    preview_path = (
        PROJECT_ROOT
        / "results"
        / "figures"
        / "stage1_map_preview.png"
    )
    saved_path = save_map_preview(
        grid_map,
        preview_path,
        positions={"A": start_a, "B": start_b},
        title=f"Stage 1 Map Preview - {grid_map.width} x {grid_map.height}",
    )

    print("\n========== VISUALIZATION ==========")
    print(f"PNG preview saved to: {saved_path}")
    print("Open this PNG file in the PyCharm Project panel to inspect the map.")


if __name__ == "__main__":
    main()
