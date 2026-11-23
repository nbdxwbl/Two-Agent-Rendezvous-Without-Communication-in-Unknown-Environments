from types import SimpleNamespace

from tests.heading_helpers import with_heading

from algorithms.edge import Edge
from algorithms.cut_dfs import CutDFS
from algorithms.directional_search import ACTION_DELTAS
from simulation.records import Action, CellState, ObservationCell


def observation(position, route):
    route = set(route)
    states = dict.fromkeys(route, CellState.FREE)
    return SimpleNamespace(
        position=position,
        visited_cells=tuple(route),
        trajectory=tuple(route),
        known_state=lambda p: states.get(p),
        known_cells=tuple(ObservationCell(p, s) for p, s in states.items()),
    )


def step(position, action):
    if action is Action.WAIT:
        return position
    dx, dy = ACTION_DELTAS[action]
    return position[0] + dx, position[1] + dy


def test_edge_keeps_cutdfs_decision_until_wait(monkeypatch):
    calls = []
    def base(self, obs):
        calls.append(obs.position)
        return Action.RIGHT
    monkeypatch.setattr(CutDFS, "select_action", base)
    policy = with_heading(Edge(handedness="left"), "up")
    obs = observation((0, 0), {(0, 0), (1, 0)})
    assert policy.select_action(obs) is Action.RIGHT
    assert not policy._edge_active
    assert calls == [(0, 0)]


def test_branch_dead_end_is_traversed_by_directed_outer_cycle_without_early_repeat(monkeypatch):
    # The current Edge implementation uses a deterministic (position, heading)
    # outer-face orbit, not the retired candidate-node graph/DFS cruise stack.
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    route = {(0, 1), (1, 1), (2, 1), (1, 0), (1, 2)}
    policy = with_heading(Edge(handedness="left"), "up")
    current = (1, 1)
    moved_edges = []
    visited_positions = {current}

    for _ in range(8):
        action = policy.select_action(observation(current, route))
        nxt = step(current, action)
        assert nxt in route
        moved_edges.append((current, nxt))
        visited_positions.add(nxt)
        current = nxt

    assert policy._edge_active
    assert len(policy._edge_cycle) == 8
    assert visited_positions == route
    # A tree-shaped cross is represented by a closed directed orbit. Each
    # directed edge appears once before the orbit returns to its start.
    assert len(moved_edges) == len(set(moved_edges)) == 8
    assert current == (1, 1)
    assert len(policy._edge_cycle_state_first) == 8


def test_cruise_never_uses_known_free_internal_shortcut(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    outer_path = {(0, 0), (1, 0), (2, 0), (2, 1), (2, 2), (1, 2), (0, 2), (0, 1)}
    inner_shortcut = {(1, 1)}
    all_free = outer_path | inner_shortcut
    policy = with_heading(Edge(handedness="right"), "right")
    current = (0, 0)
    for _ in range(10):
        action = policy.select_action(observation(current, all_free))
        nxt = step(current, action)
        if nxt == current:
            break
        assert nxt in outer_path
        current = nxt


def test_line_corridor_repeats_only_after_complete_directed_outer_cycle(monkeypatch):
    # Repeated positions are valid in the current state-orbit representation;
    # repeated (position, heading) states are only revisited after one full
    # closed cycle, not through a two-node oscillation shortcut.
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    route = {(0, 0), (1, 0), (2, 0)}
    policy = with_heading(Edge(handedness="right"), "right")
    current = (1, 0)
    actions = []
    positions = [current]

    for _ in range(8):
        action = policy.select_action(observation(current, route))
        actions.append(action)
        current = step(current, action)
        positions.append(current)

    assert policy._edge_active
    assert len(policy._edge_cycle) == 4
    assert len(policy._edge_cycle_state_first) == 4
    assert actions == [
        Action.RIGHT, Action.LEFT, Action.LEFT, Action.RIGHT,
        Action.RIGHT, Action.LEFT, Action.LEFT, Action.RIGHT,
    ]
    assert positions[0] == positions[4] == positions[8] == (1, 0)
    assert all(position in route for position in positions)
