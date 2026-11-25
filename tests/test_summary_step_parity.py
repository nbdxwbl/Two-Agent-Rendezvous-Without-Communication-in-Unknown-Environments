import numpy as np
import pytest

from examples.run_experiment import _make_policy
from maps.grid_map import GridMap
from simulation.simulator import Simulator
from tools.verification_batch_manager import _SummarySimulator


@pytest.mark.parametrize("name", ["dfs", "short_dfs", "greedy", "info", "cut_dfs", "edge", "explore_edge"])
def test_summary_steps_match_regular_simulator(name):
    grid = GridMap((np.random.default_rng(83).random((18, 23)) < 0.23).astype("B"))
    component = max(grid.connected_component_index_groups(), key=len)
    starts = [(int(i) % grid.width, int(i) // grid.width) for i in (component[0], component[-1])]

    def simulation(cls):
        policies = [_make_policy({"name": name, "handedness": hand}, agent_id=agent)
                    for agent, hand in (("A", "right"), ("B", "left"))]
        return cls(grid, *starts, *policies, max_steps=700, algorithm_seed=83, retain_history=False)

    normal, compact = simulation(Simulator), simulation(_SummarySimulator)
    normal.initialize()
    compact.initialize()
    while not normal.is_terminal:
        normal.step()
        compact._summary_step()
        assert (normal.agent_a.position, normal.agent_b.position, normal.status) == (
            compact.agent_a.position, compact.agent_b.position, compact.status
        )
    for key in ("agent_a", "agent_b"):
        assert getattr(normal.summary(), key) == getattr(compact.summary(), key)
    for key in ("algorithm_a", "algorithm_b"):
        assert getattr(normal, key).get_config() == getattr(compact, key).get_config()


def test_absorbing_wait_preserves_the_final_observation_and_counts():
    from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS

    grid = GridMap(np.zeros((3, 10), dtype="B"))
    sim = _SummarySimulator(grid, (0, 1), (9, 1),
                            ShortestBacktrackingDFS(), ShortestBacktrackingDFS(),
                            max_steps=32000, algorithm_seed=5, retain_history=False)
    sim.initialize()
    sim.algorithm_a._complete = sim.algorithm_b._complete = True
    result = sim.run()
    assert result.status.value == "timeout"
    assert result.steps == 32000
    for agent in (sim.agent_a, sim.agent_b):
        assert agent.latest_observation.step == agent.wait_count == result.steps
        assert agent.move_count == 0


def test_compact_terrain_preserves_discovery_order_across_row_segments():
    from simulation.private_memory import ObservedTerrain
    from simulation.records import CellState, ObservationCell

    known = {(-1, 0): CellState.OBSTACLE, (0, 0): CellState.FREE,
             (255, 0): CellState.FREE, (256, 0): CellState.OBSTACLE}
    terrain = ObservedTerrain.from_known_map(known)
    cells = [ObservationCell((255, 0), CellState.FREE),
             ObservationCell((256, 1), CellState.FREE)]
    assert terrain.observe(cells) == cells[1:]
    known[(256, 1)] = CellState.FREE
    assert list(terrain.items()) == list(known.items())
    assert terrain.free_count == 3
    assert terrain.get((-2, 0)) is None
