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
    assert agent_a.known_map[(-1, 0)] is CellState.OBSTACLE
    assert agent_b.known_map[(4, 2)] is CellState.OBSTACLE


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


def test_old_decision_snapshot_does_not_expose_later_observations():
    environment = Environment(generate_empty_map(5, 3))
    agent = Agent("A", (1, 1))
    agent.update_observation(environment.observe((1, 1), observer_id="A", step=0))
    old_view = agent.decision_view(step=0)
    assert isinstance(old_view.known_cells, tuple)
    assert isinstance(old_view.visited_cells, tuple)
    assert isinstance(old_view.visit_counts, tuple)
    assert isinstance(old_view.trajectory, tuple)

    from simulation.movement import resolve_action
    from simulation.records import Action
    result = resolve_action(environment, "A", agent.position, Action.RIGHT)
    agent.apply_action_result(result)
    agent.update_observation(environment.observe(agent.position, observer_id="A", step=1))

    assert (3, 1) not in old_view.known_map
    assert (3, 1) not in old_view.visited_cells
    assert len(old_view.trajectory) == 1
    assert old_view.known_map_version < agent.decision_view(step=1).known_map_version
