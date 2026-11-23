from types import SimpleNamespace

from algorithms.directional_search import (
    known_map_bfs_tree,
    reconstruct_known_map_path,
)
from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from simulation.records import Action, CellState, ObservationCell
from tests.heading_helpers import with_heading


class _CountingObservation:
    def __init__(self, position, states):
        self.position = position
        self.states = dict(states)
        self.known_map_version = 1
        self.latest_observation = SimpleNamespace(step=0, cells=())
        self.known_cells_reads = 0

    @property
    def known_cells(self):
        self.known_cells_reads += 1
        return tuple(ObservationCell(p, state) for p, state in self.states.items())

    def known_state(self, position):
        return self.states.get(position)


def _open_observation(position=(2, 2), width=5, height=5):
    states = {
        (x, y): CellState.FREE
        for y in range(height)
        for x in range(width)
    }
    return _CountingObservation(position, states)


def test_edge_unchanged_outer_cycle_does_not_rescan_known_cells():
    observation = _open_observation()
    policy = Edge(handedness="left")

    policy._prepare_outer_cycle(observation)
    first_cycle = tuple(policy._edge_cycle)
    assert observation.known_cells_reads == 1

    for _ in range(20):
        policy._prepare_outer_cycle(observation)

    assert tuple(policy._edge_cycle) == first_cycle
    assert observation.known_cells_reads == 1


def test_edge_obstacle_only_delta_keeps_contour_but_new_free_delta_rebuilds():
    observation = _open_observation()
    policy = Edge(handedness="left")
    policy._prepare_outer_cycle(observation)
    first_cycle = tuple(policy._edge_cycle)

    observation.latest_observation = SimpleNamespace(
        step=1,
        cells=(ObservationCell((8, 8), CellState.OBSTACLE),),
    )
    policy._prepare_outer_cycle(observation)
    assert tuple(policy._edge_cycle) == first_cycle
    assert not policy._edge_cycle_dirty

    observation.states[(5, 2)] = CellState.FREE
    observation.latest_observation = SimpleNamespace(
        step=2,
        cells=(ObservationCell((5, 2), CellState.FREE),),
    )
    policy._prepare_outer_cycle(observation)
    assert (5, 2) in policy._edge_free_cells_cache
    assert not policy._edge_cycle_dirty
    # The expanded FREE cell is connected to the old component, so the
    # resulting contour must include the new outer-face route.
    assert policy._edge_cycle != first_cycle


def test_edge_target_terminating_bfs_preserves_full_bfs_target_and_path():
    observation = _open_observation()
    policy = with_heading(Edge(handedness="left"), "up")
    policy._prepare_outer_cycle(observation)

    parent, _, order = known_map_bfs_tree(
        observation, observation.position, policy._heading, policy.handedness
    )
    expected_target = next(p for p in order if p in policy._edge_cycle_first)
    expected_path = reconstruct_known_map_path(parent, expected_target)

    assert policy._nearest_observed_edge_target(
        observation, observation.position
    ) == (expected_target, expected_path)


def test_explore_edge_reuses_local_state_queries_within_one_decision():
    observation = _open_observation()
    calls = {"count": 0}
    original = observation.known_state

    def counted(position):
        calls["count"] += 1
        return original(position)

    observation.known_state = counted
    policy = with_heading(ExploreEdge(handedness="left"), "up")
    policy._physical_observation = observation
    candidates = [
        (Action.LEFT, (1, 2)),
        (Action.UP, (2, 1)),
        (Action.RIGHT, (3, 2)),
    ]

    assert policy._choose_frontier_candidate(
        observation, observation.position, candidates
    ) == candidates[1]
    assert calls["count"] == 8


def test_edge_reuses_cut_free_index_without_copy_and_marks_connected_component():
    policy = Edge(handedness="left")
    free = {(x, y) for x in range(8) for y in range(8)}
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = free
    observation = SimpleNamespace(
        position=(3, 3),
        latest_observation=SimpleNamespace(step=0, cells=()),
    )

    policy._sync_edge_free_cells(observation)

    assert policy._edge_free_cells_cache is free
    assert policy._edge_free_connected
    assert policy._edge_free_version == 1


def test_edge_connected_fast_path_skips_redundant_component_label(monkeypatch):
    import algorithms.edge as edge_module

    free = {(x, y) for x in range(12) for y in range(9)}
    policy = Edge(handedness="left")
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = free
    observation = SimpleNamespace(
        position=(5, 4),
        latest_observation=SimpleNamespace(step=0, cells=()),
    )

    if edge_module._scipy_label is not None:
        def unexpected_label(*args, **kwargs):
            raise AssertionError("connected production FREE map must skip labeling")
        monkeypatch.setattr(edge_module, "_scipy_label", unexpected_label)

    policy._prepare_outer_cycle(observation)

    assert policy._edge_free_connected
    assert set(policy._edge_reachable_cells) == free
    assert policy._edge_cycle


def test_edge_disconnected_external_snapshot_keeps_exact_component_filter():
    from simulation.records import ObservationCell

    component_a = {(x, 0) for x in range(4)}
    component_b = {(x, 3) for x in range(4)}
    free = component_a | component_b
    states = {position: CellState.FREE for position in free}
    observation = SimpleNamespace(
        position=(1, 0),
        known_cells=tuple(ObservationCell(p, s) for p, s in states.items()),
        known_free_cells=tuple(free),
        latest_observation=SimpleNamespace(step=0, cells=()),
        known_state=states.get,
    )
    policy = Edge(handedness="left")

    policy._prepare_outer_cycle(observation)

    assert not policy._edge_free_connected
    assert set(policy._edge_reachable_cells) == component_a


def test_edge_invalidates_connected_fast_path_for_nonlocal_free_delta():
    policy = Edge(handedness="left")
    free = {(x, y) for x in range(5) for y in range(5)}
    policy._incremental_cache_ready = True
    policy._known_free_cells_cache = free
    observation = SimpleNamespace(
        position=(2, 2),
        latest_observation=SimpleNamespace(step=0, cells=()),
    )
    policy._sync_edge_free_cells(observation)
    assert policy._edge_free_connected

    observation.latest_observation = SimpleNamespace(
        step=1,
        cells=(ObservationCell((20, 20), CellState.FREE),),
    )
    policy._sync_edge_free_cells(observation)

    assert not policy._edge_free_connected
    assert (20, 20) in policy._edge_free_cells_cache


def test_explore_edge_cache_epoch_tracks_observation_reference():
    policy = ExploreEdge(handedness="left")
    first = _open_observation()
    second = _open_observation(position=(3, 2))

    policy._ensure_decision_cache(first)
    policy._decision_state_cache[(1, 1)] = CellState.FREE
    policy._ensure_decision_cache(second)

    assert policy._decision_cache_observation is second
    assert policy._decision_state_cache == {}


def test_edge_wall_candidate_shortcut_matches_parent_policy():
    from algorithms.dfs import DepthFirstExplorationPolicy

    observation = _open_observation()
    observation.states[(2, 1)] = CellState.OBSTACLE  # front wall
    candidates = [
        (Action.LEFT, (1, 2)),
        (Action.RIGHT, (3, 2)),
    ]
    edge = with_heading(Edge(handedness="left"), "up")
    parent = with_heading(
        DepthFirstExplorationPolicy(handedness="left"), "up"
    )

    assert edge._choose_frontier_candidate(
        observation, observation.position, candidates
    ) == parent._choose_frontier_candidate(
        observation, observation.position, candidates
    )
