from types import SimpleNamespace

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
    policy = Edge(handedness="left", initial_heading="up")
    obs = observation((0, 0), {(0, 0), (1, 0)})
    assert policy.select_action(obs) is Action.RIGHT
    assert not policy._edge_active
    assert calls == [(0, 0)]


def test_branch_dead_end_backtracks_without_two_node_oscillation(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    route = {(0, 1), (1, 1), (2, 1), (1, 0), (1, 2)}
    policy = Edge(handedness="left", initial_heading="up")
    current = (1, 1)
    actions = []
    positions = [current]
    for _ in range(12):
        action = policy.select_action(observation(current, route))
        actions.append(action)
        current = step(current, action)
        positions.append(current)
        if policy._edge_stalled:
            break

    assert policy._edge_active
    assert policy._edge_graph.branch_nodes == frozenset({(1, 1)})
    assert policy._edge_backtracks >= 1
    # Each directed candidate edge is used at most once: a dead end may be
    # returned from once, but it cannot induce repeated A-B-A-B oscillation.
    moved_edges = [(a, b) for a, b in zip(positions, positions[1:]) if a != b]
    assert len(moved_edges) == len(set(moved_edges))
    for a, b in moved_edges:
        assert policy._edge_graph.contains_edge(a, b)


def test_cruise_never_uses_known_free_internal_shortcut(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    outer_path = {(0, 0), (1, 0), (2, 0), (2, 1), (2, 2), (1, 2), (0, 2), (0, 1)}
    inner_shortcut = {(1, 1)}
    all_free = outer_path | inner_shortcut
    policy = Edge(handedness="right", initial_heading="right")
    current = (0, 0)
    for _ in range(10):
        action = policy.select_action(observation(current, all_free))
        nxt = step(current, action)
        if nxt == current:
            break
        assert nxt in outer_path
        current = nxt


def test_repeated_state_is_prevented_by_candidate_node_memory(monkeypatch):
    monkeypatch.setattr(CutDFS, "select_action", lambda self, obs: Action.WAIT)
    route = {(0, 0), (1, 0), (2, 0)}
    policy = Edge(handedness="right", initial_heading="right")
    current = (1, 0)
    seen = set()
    for _ in range(8):
        action = policy.select_action(observation(current, route))
        nxt = step(current, action)
        if nxt == current:
            break
        state = (current, nxt, tuple(policy._edge_cruise_stack))
        assert state not in seen
        seen.add(state)
        current = nxt
    assert policy._edge_stalled
