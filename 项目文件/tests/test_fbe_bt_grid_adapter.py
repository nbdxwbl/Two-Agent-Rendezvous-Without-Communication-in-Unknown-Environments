from algorithms.fbe_bt import FbeBT, FOUR, neighbors
from simulation.records import Action, CellState


class Obs:
    def __init__(self, position, known, step=0, version=1):
        self.position = position
        self._known = dict(known)
        self.step = step
        self.known_map_version = version
        self.known_free_version = version

    def known_state(self, position):
        return self._known.get(position)


def test_unknown_cells_are_frontier_seeds_in_project_observation_model():
    known = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
        (-1, 0): CellState.OBSTACLE,
        (0, 1): CellState.OBSTACLE,
        (0, -1): CellState.OBSTACLE,
        (1, 1): CellState.OBSTACLE,
        (1, -1): CellState.OBSTACLE,
    }
    policy = FbeBT()
    parent, depth = policy._reachable_free_tree(Obs((0, 0), known))
    frontiers = policy.find_frontiers(Obs((0, 0), known), parent, depth)
    assert frontiers
    assert (2, 0) in parent


def test_selected_frontier_approach_is_held_while_agent_moves_toward_it():
    known = {
        (-1, 0): CellState.OBSTACLE,
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
        (3, 0): CellState.FREE,
        (0, 1): CellState.OBSTACLE,
        (0, -1): CellState.OBSTACLE,
        (1, 1): CellState.OBSTACLE,
        (1, -1): CellState.OBSTACLE,
        (2, 1): CellState.OBSTACLE,
        (2, -1): CellState.OBSTACLE,
        (3, 1): CellState.OBSTACLE,
        (3, -1): CellState.OBSTACLE,
    }
    policy = FbeBT()
    first = policy.select_action(Obs((0, 0), known, step=0, version=1))
    selected_goal = policy.goal
    assert first is Action.RIGHT
    assert selected_goal == (3, 0)

    second = policy.select_action(Obs((1, 0), known, step=1, version=1))
    assert second is Action.RIGHT
    assert policy.goal == selected_goal

    third = policy.select_action(Obs((2, 0), known, step=2, version=1))
    assert third is Action.RIGHT
    assert policy.goal == selected_goal


def test_frontier_clustering_is_deterministic_across_repeated_calls():
    known = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (0, 1): CellState.FREE,
        (1, 1): CellState.FREE,
        (-1, 0): CellState.OBSTACLE,
        (0, -1): CellState.OBSTACLE,
    }
    obs = Obs((0, 0), known, step=0, version=1)
    policy = FbeBT()
    parent, depth = policy._reachable_free_tree(obs)
    first = policy.find_frontiers(obs, parent, depth)
    second = policy.find_frontiers(obs, parent, depth)
    assert [item["representative"] for item in first] == [
        item["representative"] for item in second
    ]
    assert [list(item["geometry"].coords) if item["geometry"].geom_type == "LineString"
            else (item["geometry"].x, item["geometry"].y) for item in first] == [
        list(item["geometry"].coords) if item["geometry"].geom_type == "LineString"
        else (item["geometry"].x, item["geometry"].y) for item in second
    ]


def test_point_to_geometry_distance_matches_shapely_for_points_and_segments():
    from shapely.geometry import LineString, Point
    from algorithms.fbe_bt import point_to_geometry_distance

    samples = [
        ((0.25, 2.0), ((0.0, 0.0),)),
        ((2.0, 1.0), ((0.0, 0.0), (4.0, 0.0))),
        ((-1.0, 1.0), ((0.0, 0.0), (0.0, 2.0), (2.0, 2.0))),
        ((3.0, 4.0), ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0))),
    ]
    for point, coords in samples:
        geometry = Point(coords[0]) if len(coords) == 1 else LineString(coords)
        assert abs(point_to_geometry_distance(point, coords) - geometry.distance(Point(point))) < 1e-12


def test_incremental_known_free_graph_matches_full_bfs_adjacency_and_order():
    known = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
        (1, 1): CellState.FREE,
        (1, -1): CellState.FREE,
        (3, 0): CellState.OBSTACLE,
    }
    obs = Obs((0, 0), known, step=0, version=1)
    policy = FbeBT()
    expected_parent, _ = policy._reachable_free_tree(obs)
    policy._update_known_free_graph(obs)
    assert set(policy._incremental_free_cells) == set(expected_parent)
    for cell in expected_parent:
        assert policy._free_adjacency[cell] == tuple(
            q for q in neighbors(cell, FOUR) if q in expected_parent
        )


def test_nearest_approach_bfs_matches_full_tree_argmin_and_first_hop():
    known = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
        (2, 1): CellState.FREE,
        (2, 2): CellState.FREE,
        (1, 2): CellState.FREE,
        (0, 2): CellState.FREE,
        (0, 1): CellState.FREE,
    }
    obs = Obs((0, 0), known, step=0, version=1)
    policy = FbeBT()
    parent, depth = policy._reachable_free_tree(obs)
    policy._update_known_free_graph(obs)
    approaches = {(2, 2), (0, 2), (2, 1), (1, 2)}
    centroid = (1.1, 2.2)
    expected = min(
        (p for p in approaches if p in parent and p != obs.position),
        key=lambda p: (depth[p],
                       (p[0] * policy.scale - centroid[0]) ** 2
                       + (p[1] * policy.scale - centroid[1]) ** 2, p),
    )
    dest, first_hop = policy._nearest_approach_path(obs.position, approaches, centroid)
    assert dest == expected
    cursor = dest
    while parent[cursor] != obs.position:
        cursor = parent[cursor]
    assert first_hop == cursor


def test_frontier_seed_order_follows_free_space_bfs_not_global_coordinate_sort():
    # Two isolated frontier seeds are encountered in BFS order from the robot.
    known = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.FREE,
        (2, 0): CellState.FREE,
        (0, 1): CellState.FREE,
        (0, 2): CellState.FREE,
        (-1, 0): CellState.OBSTACLE,
        (0, -1): CellState.OBSTACLE,
        (1, 1): CellState.OBSTACLE,
        (1, -1): CellState.OBSTACLE,
        (2, 1): CellState.OBSTACLE,
        (2, -1): CellState.OBSTACLE,
        (0, 3): CellState.OBSTACLE,
        (-1, 2): CellState.OBSTACLE,
        (1, 2): CellState.OBSTACLE,
    }
    obs = Obs((0, 0), known, step=0, version=1)
    policy = FbeBT()
    policy._update_known_free_graph(obs)
    frontiers = policy._find_frontiers_uncached(obs, policy._incremental_free_cells, None)
    # BFS first visits the north branch, so its west-side seed is emitted
    # before the farther east frontier, regardless of global coordinate sort.
    assert frontiers[0]["centroid"] == (-1.5, 1.5)
    assert frontiers[-1]["centroid"] == (4.5, 0.0)


def test_centroid_suppression_matches_buffer_contains_not_cellwise_coverage():
    from algorithms.fbe_bt import disk_at

    policy = FbeBT()
    trace = {(0, 0): {(0.0, 0.0): 1}}
    inside = (1.0, 0.0)
    boundary = (1.5, 0.0)
    assert policy.inside_trace(inside, trace) is disk_at((0.0, 0.0)).contains(
        __import__("shapely").Point(inside)
    )
    assert policy.inside_trace(boundary, trace) is disk_at((0.0, 0.0)).contains(
        __import__("shapely").Point(boundary)
    )


def test_expired_trace_creates_nonempty_bt_frontier_after_source_expression_fix():
    policy = FbeBT()
    for t, x in ((0.0, 0.0), (2.0, 0.5), (4.0, 1.0), (6.0, 1.5)):
        policy.sample(t, (x, 0.0))
    policy.decay_count = 0
    policy.sample(340.0, (3.0, 0.0))
    assert policy.boundaries
    assert any(not geometry.is_empty for geometry in policy.boundaries)
