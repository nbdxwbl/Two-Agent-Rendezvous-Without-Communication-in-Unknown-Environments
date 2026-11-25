import numpy as np

from algorithms.fbe_bt import FbeBT
from maps.grid_map import GridMap
from simulation.simulator import Simulator


def test_fbe_bt_treats_absent_cells_as_unknown_and_starts_moving():
    grid = np.ones((12, 12), dtype=np.uint8)
    grid[1:11, 1:11] = 0

    simulator = Simulator(
        GridMap(grid), (1, 1), (10, 10), FbeBT(), FbeBT(), max_steps=200
    )
    summary = simulator.run()

    assert summary.agent_a["move_count"] > 0
    assert summary.agent_b["move_count"] > 0
    assert summary.agent_a["unique_visited_cells"] > 1
    assert summary.agent_b["unique_visited_cells"] > 1


def test_fbe_bt_runs_through_trace_decay_without_geometry_errors():
    from pathlib import Path
    import json

    from maps.map_loader import load_movingai_map

    root = Path(__file__).resolve().parents[1]
    map_path = root / "maps/benchmarks/movingai/random/random_low_32.map"
    scenario_path = root / (
        "configs/scenarios/movingai/random_low_32/"
        "movingai_random_low_32_4conn_distinct_samecomp_seed2031_S_cb0fdace4239.json"
    )
    grid_map = load_movingai_map(map_path)
    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
    simulator = Simulator(
        grid_map,
        tuple(scenario["agent_a_start"]),
        tuple(scenario["agent_b_start"]),
        FbeBT(),
        FbeBT(),
        max_steps=300,
        retain_history=False,
    )
    summary = simulator.run()

    assert summary.steps <= 300
    assert summary.agent_a["move_count"] > 0
    assert summary.agent_b["move_count"] > 0


def test_maze_corridor1_seed2026_does_not_enter_long_two_cell_ping_pong():
    from pathlib import Path

    from maps.map_loader import load_movingai_map

    root = Path(__file__).resolve().parents[1]
    grid_map = load_movingai_map(
        root / "maps/benchmarks/movingai/maze/maze_corridor1_32.map"
    )
    simulator = Simulator(
        grid_map, (28, 5), (19, 23), FbeBT(), FbeBT(),
        max_steps=938, algorithm_seed=2026, retain_history=True,
    )
    summary = simulator.run()

    assert summary.steps < 938
    assert summary.agent_a["wait_count"] <= 2
    assert summary.agent_b["wait_count"] <= 2
    for agent in (simulator.agent_a, simulator.agent_b):
        trajectory = agent.trajectory
        longest = 0
        current = 0
        for i in range(2, len(trajectory)):
            if trajectory[i] == trajectory[i - 2] and trajectory[i] != trajectory[i - 1]:
                current += 1
                longest = max(longest, current)
            else:
                current = 0
        assert longest <= 3
