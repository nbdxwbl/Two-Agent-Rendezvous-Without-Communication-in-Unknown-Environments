from types import SimpleNamespace
from importlib.util import find_spec

from tests.heading_helpers import with_heading

from algorithms.cut_dfs import CutDFS
from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.names import (
    algorithm_result_label,
    canonical_algorithm_name,
    handedness_from_alias,
    supported_algorithm_names,
)
from simulation.records import Action, CellState, ObservationCell


def _full_open_map_observation(position, width=5, height=5, visited=(), obstacles=()):
    states = {}
    cells = []
    obstacle_set = set(obstacles)
    for y in range(-1, height + 1):
        for x in range(-1, width + 1):
            p = (x, y)
            if 0 <= x < width and 0 <= y < height:
                state = CellState.OBSTACLE if p in obstacle_set else CellState.FREE
            else:
                state = CellState.OBSTACLE
            states[p] = state
            cells.append(ObservationCell(p, state))
    visited_set = set(visited)
    return SimpleNamespace(
        position=position,
        known_state=lambda p: states.get(p),
        known_cells=tuple(cells),
        known_free_cells=tuple(p for p, s in states.items() if s is CellState.FREE),
        visited_cells=tuple(visited_set),
        has_visited=lambda p: p in visited_set,
        known_map_version=1,
    )



class _IncrementalGridSensor:
    """Five-cell private sensor; never exposes unobserved map cells."""

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.known = {}

    def observe(self, position, visited=()):
        x, y = position
        for dx, dy in ((0, 0), (0, -1), (1, 0), (0, 1), (-1, 0)):
            cell = (x + dx, y + dy)
            if not (0 <= cell[0] < self.width and 0 <= cell[1] < self.height):
                state = CellState.OBSTACLE
            else:
                state = CellState.FREE
            self.known[cell] = state
        visited_set = set(visited)
        return SimpleNamespace(
            position=position,
            known_state=lambda p: self.known.get(p),
            known_cells=tuple(ObservationCell(p, state) for p, state in self.known.items()),
            known_free_cells=tuple(p for p, state in self.known.items() if state is CellState.FREE),
            visited_cells=tuple(visited_set),
            has_visited=lambda p: p in visited_set,
            known_map_version=len(self.known),
        )

def _step(position, action):
    dxdy = {
        Action.UP: (0, -1),
        Action.RIGHT: (1, 0),
        Action.DOWN: (0, 1),
        Action.LEFT: (-1, 0),
        Action.WAIT: (0, 0),
    }
    dx, dy = dxdy[action]
    return position[0] + dx, position[1] + dy


def test_edge_registered_and_old_corner_names_are_not_supported():
    assert canonical_algorithm_name("edge_left") == "edge"
    assert canonical_algorithm_name("edge_right") == "edge"
    assert canonical_algorithm_name("explore_edge_left") == "explore_edge"
    assert handedness_from_alias("explore_edge_right") == "right"
    assert algorithm_result_label("edge", "left") == "edge_L"
    assert "edge" in supported_algorithm_names()
    assert "explore_edge" in supported_algorithm_names()
    assert "corner" not in supported_algorithm_names()
    assert "explore_corner" not in supported_algorithm_names()
    assert find_spec("algorithms.corner") is None
    assert find_spec("algorithms.explore_corner") is None


def test_edge_inherits_cut_dfs_backtracking_without_changing_its_target_policy():
    # Edge is only a completion-time fallback. Before fallback activation,
    # its DFS/BFS backtracking implementation must be exactly CutDFS's.
    assert Edge._select_backtrack_action is CutDFS._select_backtrack_action
    assert Edge._advance_route is CutDFS._advance_route
    assert ExploreEdge._select_backtrack_action is CutDFS._select_backtrack_action
    assert ExploreEdge._advance_route is CutDFS._advance_route
    config = with_heading(Edge(handedness="right"), "up").get_config()
    assert config["backtracking"] == "scheme_c_shortest_path"
    assert config["stack_target_policy"] == "nearest_pending_ancestor_branch"
    assert config["edge_activation_policy"] == "activate_only_after_inherited_cut_dfs_returns_wait"
    assert config["version"] == "1.3"
    explore_config = with_heading(ExploreEdge(handedness="right"), "up").get_config()
    assert explore_config["version"] == "2.4"


def test_wait_triggers_bfs_to_nearest_reachable_observed_outer_edge(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    policy = with_heading(Edge(handedness="left"), "up")
    observation = _full_open_map_observation((2, 2))

    action = policy.select_action(observation)

    # BFS tie-breaking under left priority reaches the left perimeter first.
    assert action is Action.LEFT
    assert policy._edge_active
    assert policy._edge_target == (0, 2)
    assert policy._edge_path == [(2, 2), (1, 2), (0, 2)]


def test_left_and_right_handed_agents_follow_opposite_directions_on_top_edge():
    observation = _full_open_map_observation((2, 0))
    left = with_heading(Edge(handedness="left"), "up")
    right = with_heading(Edge(handedness="right"), "up")
    for policy in (left, right):
        policy._edge_active = True
        policy._edge_following = True
        policy._edge_target = (2, 0)
        policy._edge_path = [(2, 0)]

    assert left.select_action(observation) is Action.RIGHT
    assert right.select_action(observation) is Action.LEFT


def test_left_hand_follower_turns_around_outer_top_right_corner():
    observation = _full_open_map_observation((4, 0))
    policy = with_heading(Edge(handedness="left"), "right")
    policy._edge_active = True
    policy._edge_following = True
    policy._edge_target = (4, 0)
    policy._edge_path = [(4, 0)]

    assert policy.select_action(observation) is Action.DOWN



def test_outer_border_obstacle_is_followed_as_part_of_observed_perimeter():
    # The obstacle is on the outermost row and is diagonally adjacent to an
    # observed BOUNDARY marker. The left-hand follower first steps around it,
    # then re-acquires that outer wall on its hand side.
    policy = with_heading(Edge(handedness="left"), "right")
    policy._edge_active = True
    policy._edge_following = True
    policy._edge_target = (2, 0)
    policy._edge_path = [(2, 0)]
    observation = _full_open_map_observation(
        (2, 0), obstacles={(3, 0)}
    )
    assert policy.select_action(observation) is Action.DOWN

    observation_after_detour = _full_open_map_observation(
        (2, 1), obstacles={(3, 0)}
    )
    policy._heading = Action.DOWN
    assert policy.select_action(observation_after_detour) is Action.RIGHT

def test_no_boundary_marker_uses_private_exterior_flood(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    states = {(x, y): CellState.FREE for x in range(3) for y in range(3)}
    observation = SimpleNamespace(
        position=(1, 1),
        known_state=lambda p: states.get(p),
        known_cells=tuple(ObservationCell(p, s) for p, s in states.items()),
        known_free_cells=tuple(states),
        visited_cells=((1, 1),),
        has_visited=lambda p: p == (1, 1),
        known_map_version=1,
    )
    policy = with_heading(Edge(handedness="right"), "up")

    assert policy.select_action(observation) is Action.RIGHT
    assert policy._edge_active
    assert not policy._edge_stalled
    assert not policy.is_complete
    assert policy._edge_target == (2, 1)


def test_edge_fallback_circulates_opposite_ways_and_agents_rendezvous(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    policy_a = with_heading(Edge(handedness="left"), "up")
    policy_b = with_heading(Edge(handedness="right"), "up")
    position_a = (2, 2)
    position_b = (3, 3)

    for _ in range(40):
        observation_a = _full_open_map_observation(position_a)
        observation_b = _full_open_map_observation(position_b)
        action_a = policy_a.select_action(observation_a)
        action_b = policy_b.select_action(observation_b)
        position_a = _step(position_a, action_a)
        position_b = _step(position_b, action_b)
        if (
            position_a == position_b
            or abs(position_a[0] - position_b[0])
            + abs(position_a[1] - position_b[1]) <= 1
        ):
            break

    assert (
        position_a == position_b
        or abs(position_a[0] - position_b[0])
        + abs(position_a[1] - position_b[1]) <= 1
    )
    assert policy_a._edge_moves > 0
    assert policy_b._edge_moves > 0


def test_no_fallback_while_base_exploration_is_still_moving(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.RIGHT)
    policy = with_heading(Edge(handedness="left"), "up")
    observation = _full_open_map_observation((2, 2))
    assert policy.select_action(observation) is Action.RIGHT
    assert not policy._edge_active


def test_cut_scans_once(monkeypatch):
    policy = CutDFS()
    calls = []
    monkeypatch.setattr(policy, "_enclosed_components", lambda obs: calls.append(1) or [])
    observation = SimpleNamespace(trajectory=((0, 0),), known_map_version=1)
    policy._update_pruning(observation)
    policy._update_pruning(observation)
    assert calls == [1]


def test_opposite_hand_following_meets_using_only_incremental_five_cell_observations(monkeypatch):
    # Both agents start on opposite sides of an open rectangular map. Their
    # policies are forced into the fallback state, but each private sensor
    # reveals only center + four cardinal cells as the agent moves.
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    sensor_a = _IncrementalGridSensor(6, 6)
    sensor_b = _IncrementalGridSensor(6, 6)
    policy_a = with_heading(Edge(handedness="left"), "up")
    policy_b = with_heading(Edge(handedness="right"), "up")
    position_a = (0, 2)
    position_b = (5, 3)
    visited_a = {position_a}
    visited_b = {position_b}

    met = False
    for _ in range(24):
        observation_a = sensor_a.observe(position_a, visited_a)
        observation_b = sensor_b.observe(position_b, visited_b)
        action_a = policy_a.select_action(observation_a)
        action_b = policy_b.select_action(observation_b)
        next_a = _step(position_a, action_a)
        next_b = _step(position_b, action_b)
        position_a, position_b = next_a, next_b
        visited_a.add(position_a)
        visited_b.add(position_b)
        if (
            position_a == position_b
            or abs(position_a[0] - position_b[0])
            + abs(position_a[1] - position_b[1]) <= 1
        ):
            met = True
            break

    assert met
    assert policy_a._edge_moves > 0
    assert policy_b._edge_moves > 0
    assert policy_a._edge_stalled is False
    assert policy_b._edge_stalled is False
