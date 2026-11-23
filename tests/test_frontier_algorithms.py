from __future__ import annotations

from tests.heading_helpers import with_heading

from algorithms.greedy_frontier import GreedyFrontierExplorationPolicy
from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS
from experiments.experiment_config import ExperimentConfig
from simulation.records import Action, CellState


class Observation:
    """Small private-map observation fixture for policy-level tests."""

    def __init__(self, position, known, visited=(), version=1):
        self.position = position
        self._known = dict(known)
        self._visited = set(visited)
        self.known_map_version = version

    def known_state(self, position):
        return self._known.get(position)

    def has_visited(self, position):
        return position in self._visited


def test_greedy_frontier_uses_left_right_order_for_equal_distance_targets():
    known = {
        (0, 0): CellState.FREE,
        (-1, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (0, -1): CellState.OBSTACLE,
        (0, 1): CellState.OBSTACLE,
    }
    observation = Observation((0, 0), known, visited={(0, 0)})

    left = with_heading(GreedyFrontierExplorationPolicy("left"), "up")
    right = with_heading(GreedyFrontierExplorationPolicy("right"), "up")

    assert left.select_action(observation) is Action.LEFT
    assert left.target == (-1, 0)
    assert right.select_action(observation) is Action.RIGHT
    assert right.target == (1, 0)


def test_greedy_frontier_navigates_only_through_known_free_cells():
    known = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
        (0, -1): CellState.OBSTACLE,
        (0, 1): CellState.OBSTACLE,
        (1, -1): CellState.OBSTACLE,
        (1, 1): CellState.OBSTACLE,
        (2, -1): CellState.OBSTACLE,
    }
    observation = Observation((0, 0), known, visited={(0, 0)})
    policy = with_heading(GreedyFrontierExplorationPolicy("left"), "up")

    assert policy.select_action(observation) is Action.RIGHT
    assert policy.target == (2, 0)


def test_greedy_frontier_completes_when_no_reachable_frontier_remains():
    known = {
        (0, 0): CellState.FREE,
        (0, -1): CellState.OBSTACLE,
        (1, 0): CellState.OBSTACLE,
        (0, 1): CellState.OBSTACLE,
        (-1, 0): CellState.OBSTACLE,
    }
    policy = with_heading(GreedyFrontierExplorationPolicy("left"), "up")

    assert policy.select_action(Observation((0, 0), known, visited={(0, 0)})) is Action.WAIT
    assert policy.is_complete


def test_shortest_backtracking_dfs_uses_shortcut_to_pending_stack_branch():
    a, b, c, current, branch = (0, 0), (0, 1), (1, 1), (1, 0), (-1, 0)
    known = {
        a: CellState.FREE,
        b: CellState.FREE,
        c: CellState.FREE,
        current: CellState.FREE,
        branch: CellState.FREE,
        (0, -1): CellState.OBSTACLE,
        (1, -1): CellState.OBSTACLE,
        (2, 0): CellState.OBSTACLE,
        (2, 1): CellState.OBSTACLE,
        (1, 2): CellState.OBSTACLE,
        (0, 2): CellState.OBSTACLE,
        (-1, 1): CellState.OBSTACLE,
        (-2, 0): CellState.OBSTACLE,
    }
    visited = {a, b, c, current}
    observation = Observation(current, known, visited=visited)
    policy = with_heading(ShortestBacktrackingDFS("left"), "right")
    policy._wall_contacted = True
    policy._stack = [a, b, c, current]
    policy._parent = {a: None, b: a, c: b, current: c}
    policy._discovered = set(visited)

    # The DFS-tree return is three edges; the known-map shortcut is one edge.
    assert policy.select_action(observation) is Action.LEFT
    assert policy._route_target == a
    assert policy._stack_backtrack_events == 1
    assert policy._estimated_saved_moves == 2

    # On arrival, the original left-priority DFS resumes at the branch point.
    arrival = Observation(a, known, visited=visited, version=1)
    assert policy.select_action(arrival) is Action.LEFT
    assert policy.search_stack == (a,)
    assert branch in policy.parent_map and policy.parent_map[branch] == a


def test_shortest_backtracking_dfs_uses_global_frontier_after_stack_is_exhausted():
    current, corridor, target = (0, 0), (1, 0), (2, 0)
    known = {
        current: CellState.FREE,
        corridor: CellState.FREE,
        target: CellState.FREE,
        (0, -1): CellState.OBSTACLE,
        (0, 1): CellState.OBSTACLE,
        (-1, 0): CellState.OBSTACLE,
        (1, -1): CellState.OBSTACLE,
        (1, 1): CellState.OBSTACLE,
        (2, -1): CellState.OBSTACLE,
    }
    visited = {current, corridor}
    observation = Observation(current, known, visited=visited)
    policy = with_heading(ShortestBacktrackingDFS("left"), "up")
    policy._wall_contacted = True
    policy._stack = [current]
    policy._parent = {current: None}
    policy._discovered = {current, corridor}

    assert policy.select_action(observation) is Action.RIGHT
    assert policy._route_kind == "frontier"
    assert policy._route_target == target
    assert policy._frontier_relocation_events == 1

    # Continue through the already-known corridor, then resume DFS at target.
    corridor_observation = Observation(
        corridor, known, visited=visited, version=1
    )
    assert policy.select_action(corridor_observation) is Action.RIGHT

    branch = (2, 1)
    arrival_known = dict(known)
    arrival_known.update({
        branch: CellState.FREE,
        (3, 0): CellState.OBSTACLE,
        (2, 1): CellState.FREE,
        (2, -1): CellState.OBSTACLE,
    })
    arrival = Observation(
        target, arrival_known, visited=visited | {target}, version=2
    )
    assert policy.select_action(arrival) is Action.DOWN
    assert policy.search_stack == (target,)
    assert policy.parent_map[branch] == target


def test_new_algorithm_names_are_accepted_by_experiment_config():
    base = {
        "experiment_name": "new-algorithm-config-test",
        "map": {
            "source": "generated",
            "width": 8,
            "height": 8,
            "obstacle_ratio": 0.1,
        },
        "scenario": {"connectivity": 4},
        "algorithms": {
            "agent_a": {"name": "greedy_frontier", "handedness": "left"},
            "agent_b": {
                "name": "dfs_shortest_backtracking",
                "handedness": "right",
            },
        },
        "simulation": {"max_steps": "2n"},
    }
    ExperimentConfig._validate(base)


def test_new_algorithm_configs_are_independent_and_report_private_map_scope():
    greedy = with_heading(GreedyFrontierExplorationPolicy("right"), "down")
    shortest = with_heading(ShortestBacktrackingDFS("left"), "up")

    assert greedy.get_config()["information_scope"] == "private_known_map_only"
    assert shortest.get_config()["information_scope"] == "private_known_map_only"
    assert greedy.get_config()["handedness"] == "right"
    assert shortest.get_config()["handedness"] == "left"
    assert greedy._resolved_frontiers is not shortest._discovered


def test_new_algorithms_are_registered_in_the_unified_factory():
    from examples.run_experiment import _make_policy

    greedy = _make_policy({"name": "greedy_frontier", "handedness": "right"})
    shortest = _make_policy({
        "name": "dfs_shortest_backtracking",
        "handedness": "left",
    })
    shortest_alias = _make_policy({"name": "dfs_shortest_right"})

    assert isinstance(greedy, GreedyFrontierExplorationPolicy)
    assert greedy.handedness == "right"
    assert isinstance(shortest, ShortestBacktrackingDFS)
    assert shortest.handedness == "left"
    assert isinstance(shortest_alias, ShortestBacktrackingDFS)
    assert shortest_alias.handedness == "right"


def _run_private_map_policy(policy, free_cells, start, max_steps=500):
    min_x = min(x for x, _ in free_cells) - 1
    max_x = max(x for x, _ in free_cells) + 1
    min_y = min(y for _, y in free_cells) - 1
    max_y = max(y for _, y in free_cells) + 1
    known = {}
    visited = {start}
    position = start
    version = 0

    def observe():
        nonlocal version
        for dx, dy in ((0, 0), (0, -1), (1, 0), (0, 1), (-1, 0)):
            cell = (position[0] + dx, position[1] + dy)
            if cell not in known:
                version += 1
            if not (min_x <= cell[0] <= max_x and min_y <= cell[1] <= max_y):
                known[cell] = CellState.OBSTACLE
            else:
                known[cell] = (
                    CellState.FREE if cell in free_cells else CellState.OBSTACLE
                )

    observe()
    policy.reset(seed=7)
    for _ in range(max_steps):
        action = policy.select_action(
            Observation(position, known, visited=visited, version=version)
        )
        if action is Action.WAIT:
            if policy.is_complete:
                break
            continue
        delta = {
            Action.UP: (0, -1),
            Action.RIGHT: (1, 0),
            Action.DOWN: (0, 1),
            Action.LEFT: (-1, 0),
        }[action]
        target = (position[0] + delta[0], position[1] + delta[1])
        assert known.get(target) is CellState.FREE
        assert target in free_cells
        position = target
        visited.add(position)
        observe()
    else:
        raise AssertionError("Policy did not complete within the test step limit")

    assert policy.is_complete
    assert {p for p, state in known.items() if state is CellState.FREE} == free_cells
    return visited


def test_frontier_policies_explore_a_small_maze_without_unknown_moves():
    free_cells = {
        (x, y) for x in range(1, 8) for y in range(1, 8)
    }
    free_cells -= {(3, y) for y in range(2, 7) if y != 4}
    free_cells -= {(x, 5) for x in range(2, 7) if x != 5}
    start = (1, 1)

    greedy_visited = _run_private_map_policy(
        GreedyFrontierExplorationPolicy("left"), free_cells, start
    )
    shortest_visited = _run_private_map_policy(
        ShortestBacktrackingDFS("left"), free_cells, start
    )

    assert start in greedy_visited and start in shortest_visited
    assert len(shortest_visited) == len(free_cells)


def test_cut_dfs_prunes_an_unknown_component_enclosed_by_own_trajectory():
    from algorithms.cut_dfs import CutDFS, _PrunedObservationView
    from simulation.records import CellState, LocalObservation, ObservationCell, AgentObservation

    ring = (
        (0, 0), (1, 0), (2, 0),
        (2, 1), (2, 2), (1, 2),
        (0, 2), (0, 1), (0, 0),
    )
    known = tuple(ObservationCell(position, CellState.FREE) for position in set(ring[:-1]))
    local = LocalObservation("A", 8, (0, 0), tuple())
    observation = AgentObservation(
        agent_id="A",
        step=8,
        position=(0, 0),
        known_cells=known,
        visited_cells=set(ring[:-1]),
        visit_counts=tuple(),
        trajectory=ring,
        latest_observation=local,
        known_map_version=len(known),
    )
    policy = with_heading(CutDFS("left"), "up")
    policy._update_pruning(observation)

    assert (1, 1) in policy._pruned_cells
    view = _PrunedObservationView(observation, policy._pruned_cells)
    # Pruning is an exploration label, not a physical obstacle. The cell
    # remains physically UNKNOWN while being excluded from exploration.
    assert view.known_state((1, 1)) is None
    assert view.is_pruned((1, 1))
    assert view.known_state((0, 0)) is CellState.FREE
    assert policy.get_config()["pruned_cell_count"] == 1
    assert policy.get_config()["prune_events"] == 1
    assert (0, 0) not in policy._pruned_cells  # The trajectory boundary remains usable.


def test_cut_dfs_does_not_prune_an_open_trajectory():
    from algorithms.cut_dfs import CutDFS
    from simulation.records import CellState, LocalObservation, ObservationCell, AgentObservation

    path = ((0, 0), (1, 0), (2, 0))
    known = tuple(ObservationCell(position, CellState.FREE) for position in path)
    local = LocalObservation("A", 2, (2, 0), tuple())
    observation = AgentObservation(
        agent_id="A", step=2, position=(2, 0), known_cells=known,
        visited_cells=set(path), visit_counts=tuple(), trajectory=path,
        latest_observation=local, known_map_version=len(known),
    )
    policy = with_heading(CutDFS("right"), "right")
    policy._update_pruning(observation)
    assert not policy._pruned_cells
    assert policy.get_config()["prune_events"] == 0


def test_cut_dfs_is_registered_with_short_name_and_hand_priority():
    from algorithms.cut_dfs import CutDFS
    from examples.run_experiment import _make_policy
    policy = _make_policy({"name": "cut_dfs", "handedness": "right"})
    assert isinstance(policy, CutDFS)
    assert policy.name == "cut_dfs"
    assert policy.handedness == "right"



def test_wait_and_demo_have_distinct_short_names():
    from examples.run_experiment import _make_policy
    wait = _make_policy({"name": "wait"})
    demo = _make_policy({"name": "demo", "action": "wait"})
    assert wait.name == "wait"
    assert demo.name == "demo"


def test_cut_dfs_does_not_prune_a_ring_with_an_open_gap():
    from algorithms.cut_dfs import CutDFS
    from simulation.records import AgentObservation, CellState, LocalObservation, ObservationCell

    path = ((0, 0), (1, 0), (2, 0), (2, 1), (2, 2), (1, 2), (0, 2))
    known = tuple(ObservationCell(position, CellState.FREE) for position in path)
    observation = AgentObservation(
        agent_id="A", step=len(path) - 1, position=path[-1], known_cells=known,
        visited_cells=set(path), visit_counts=tuple(), trajectory=path,
        latest_observation=LocalObservation("A", len(path) - 1, path[-1], tuple()),
        known_map_version=len(known),
    )
    policy = with_heading(CutDFS("left"), "up")
    policy._update_pruning(observation)
    assert not policy._pruned_cells
