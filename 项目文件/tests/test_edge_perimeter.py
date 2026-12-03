from types import SimpleNamespace

from algorithms.edge_perimeter import extract_outer_perimeter
from simulation.records import CellState, ObservationCell


def _observation(route_nodes, states=None, *, current=None, trajectory=()):
    route_nodes = set(route_nodes)
    states = dict(states or {})
    for position in route_nodes:
        states.setdefault(position, CellState.FREE)
    if current is None:
        current = next(iter(route_nodes), (0, 0))
    states.setdefault(current, CellState.FREE)
    return SimpleNamespace(
        position=current,
        visited_cells=tuple(route_nodes),
        trajectory=tuple(trajectory),
        known_state=lambda position: states.get(position),
        known_cells=tuple(ObservationCell(p, state) for p, state in states.items()),
    )


def _ring(minimum=0, maximum=4):
    return {
        *((x, minimum) for x in range(minimum, maximum + 1)),
        *((x, maximum) for x in range(minimum, maximum + 1)),
        *((minimum, y) for y in range(minimum, maximum + 1)),
        *((maximum, y) for y in range(minimum, maximum + 1)),
    }


def test_exterior_flood_blocks_only_visited_route_not_physical_cell_states():
    route = _ring(0, 4)
    states = {
        (2, 2): CellState.OBSTACLE,
        (2, 1): CellState.OBSTACLE,
        (1, 2): CellState.UNKNOWN,
        (-1, 1): CellState.OBSTACLE,
        (-1, 2): CellState.OBSTACLE,
        (-1, 3): CellState.UNKNOWN,
    }
    graph = extract_outer_perimeter(_observation(route, states))

    # The route ring blocks the center, while walls and UNKNOWN
    # remain transparent to the identification flood when they are not route.
    assert (2, 2) not in graph.exterior_cells
    assert (2, 1) not in graph.exterior_cells  # it is inside the closed ring
    assert (-1, 1) in graph.exterior_cells
    assert (-1, 2) in graph.exterior_cells
    assert (-1, 3) in graph.exterior_cells
    assert graph.route_nodes == frozenset(route)


def test_rectangular_route_ring_is_extracted_as_outer_cycle():
    route = _ring(0, 4)
    graph = extract_outer_perimeter(_observation(route))

    assert graph.edge_count == 16
    assert graph.candidate_nodes == frozenset(route)
    assert len(graph.components) == 1
    assert all(graph.degree(node) == 2 for node in route)
    assert not graph.branch_nodes
    assert not graph.dead_end_nodes


def test_nested_internal_loop_is_not_mistaken_for_global_outer_route():
    outer = _ring(0, 8)
    inner = _ring(3, 5)
    graph = extract_outer_perimeter(_observation(outer | inner))

    assert graph.candidate_nodes == frozenset(outer)
    assert graph.edge_count == 32
    assert not (graph.candidate_nodes & inner)


def test_branch_and_dead_ends_are_retained_in_candidate_graph():
    # A tree has no enclosed face, so every edge is incident to the exterior.
    route = {(1, 1), (0, 1), (2, 1), (1, 0), (1, 2)}
    graph = extract_outer_perimeter(_observation(route, current=(1, 1)))

    assert graph.candidate_nodes == frozenset(route)
    assert graph.edge_count == 4
    assert graph.branch_nodes == frozenset({(1, 1)})
    assert graph.dead_end_nodes == frozenset({(0, 1), (2, 1), (1, 0), (1, 2)})
    assert graph.degree((1, 1)) == 4


def test_diagonal_touch_does_not_create_a_flood_barrier():
    route = {(0, 0), (1, 1)}
    graph = extract_outer_perimeter(_observation(route))

    assert (1, 0) in graph.exterior_cells
    assert (0, 1) in graph.exterior_cells
    assert not graph.candidate_edges
    assert not graph.candidate_nodes


def test_non_free_visited_cells_are_not_movement_nodes():
    route = {(0, 0), (1, 0), (2, 0)}
    states = {
        (0, 0): CellState.FREE,
        (1, 0): CellState.OBSTACLE,
        (2, 0): CellState.FREE,
    }
    graph = extract_outer_perimeter(_observation(route, states))

    assert graph.route_nodes == frozenset({(0, 0), (2, 0)})
    assert not graph.candidate_edges
    assert not graph.candidate_nodes


def test_hand_side_tracks_exterior_and_reverses_with_edge_direction():
    graph = extract_outer_perimeter(_observation(_ring(0, 4)))

    # The top outer edge is traversed eastward with exterior on its left
    # (screen coordinates: north is the left side of eastward motion).
    assert graph.exterior_on_hand((1, 0), (2, 0), "left")
    assert not graph.exterior_on_hand((1, 0), (2, 0), "right")
    assert graph.exterior_on_hand((2, 0), (1, 0), "right")
    assert not graph.exterior_on_hand((2, 0), (1, 0), "left")


def test_every_candidate_edge_is_four_neighbor_and_known_free():
    route = _ring(0, 4) | {(2, 2), (2, 3)}
    graph = extract_outer_perimeter(_observation(route))

    for source, target in graph.candidate_edges:
        assert source in graph.route_nodes
        assert target in graph.route_nodes
        assert abs(source[0] - target[0]) + abs(source[1] - target[1]) == 1
        assert graph.neighbors(source).count(target) == 1
        assert graph.neighbors(target).count(source) == 1


def test_empty_or_unverifiable_private_route_produces_no_candidates():
    empty = SimpleNamespace(
        position=(0, 0), visited_cells=(), known_state=lambda _position: None
    )
    graph = extract_outer_perimeter(empty)
    assert not graph.route_nodes
    assert not graph.exterior_cells
    assert not graph.candidate_nodes
    assert not graph.candidate_edges

    no_private_state = SimpleNamespace(
        position=(0, 0), visited_cells=((0, 0),)
    )
    graph_without_state = extract_outer_perimeter(no_private_state)
    assert not graph_without_state.route_nodes
    assert not graph_without_state.candidate_nodes


def test_legacy_boundary_serialization_normalizes_to_obstacle():
    cell = ObservationCell.from_dict({"position": [3, 4], "state": "BOUNDARY"})
    assert cell.state is CellState.OBSTACLE
