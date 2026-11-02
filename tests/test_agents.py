from maps.map_generator import generate_empty_map
from simulation.agent import Agent
from simulation.environment import Environment
from simulation.records import CellState


def test_agents_keep_independent_private_maps():
    grid_map = generate_empty_map(4, 3)
    environment = Environment(grid_map)
    agent_a = Agent("A", (0, 0))
    agent_b = Agent("B", (3, 2))

    agent_a.update_observation(environment.observe((0, 0), observer_id="A", step=0))
    agent_b.update_observation(environment.observe((3, 2), observer_id="B", step=0))

    assert (1, 0) in agent_a.known_map
    assert (1, 0) not in agent_b.known_map
    assert (-1, 0) in agent_a.known_map
    assert agent_a.known_map[(-1, 0)] is CellState.BOUNDARY
    assert agent_b.known_map[(4, 2)] is CellState.BOUNDARY


def test_decision_view_is_a_private_defensive_snapshot():
    environment = Environment(generate_empty_map(3, 3))
    agent = Agent("A", (1, 1))
    agent.update_observation(environment.observe((1, 1), observer_id="A", step=0))

    view = agent.decision_view(step=0)
    copied_map = view.known_map
    copied_map[(1, 1)] = CellState.OBSTACLE

    assert agent.known_map[(1, 1)] is CellState.FREE
    assert not hasattr(view, "environment")
    assert not hasattr(view, "other_agent")
    assert not hasattr(view, "position_b")
    assert len(view.latest_observation.cells) == 5
