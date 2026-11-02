import pytest

from maps.map_generator import generate_empty_map
from maps.map_loader import load_movingai_map
from simulation.position_validator import (
    PositionValidationError,
    sample_start_positions,
    validate_position,
    validate_start_positions,
)


def test_valid_position():
    grid_map = generate_empty_map(5, 5)

    assert validate_position(grid_map, (2, 3)) == (2, 3)


def test_reject_out_of_bounds_position():
    grid_map = generate_empty_map(5, 5)

    with pytest.raises(PositionValidationError, match="out of bounds"):
        validate_position(grid_map, (5, 2))


def test_reject_blocked_position(tmp_path):
    path = tmp_path / "blocked.map"
    path.write_text(
        "type octile\nheight 2\nwidth 2\nmap\n.@\n..\n",
        encoding="ascii",
    )
    grid_map = load_movingai_map(path)

    with pytest.raises(PositionValidationError, match="blocked cell"):
        validate_position(grid_map, (1, 0))


def test_reject_non_integer_position():
    grid_map = generate_empty_map(5, 5)

    with pytest.raises(PositionValidationError, match="integers"):
        validate_position(grid_map, (1.5, 2))


def test_reject_same_start_when_distinct_required():
    grid_map = generate_empty_map(5, 5)

    with pytest.raises(PositionValidationError, match="identical"):
        validate_start_positions(
            grid_map,
            (2, 2),
            (2, 2),
            require_distinct=True,
        )


def test_allow_same_start_when_explicitly_requested():
    grid_map = generate_empty_map(5, 5)

    assert validate_start_positions(
        grid_map,
        (2, 2),
        (2, 2),
        require_distinct=False,
    )


def test_reject_starts_in_disconnected_components(tmp_path):
    path = tmp_path / "two_rooms.map"
    path.write_text(
        "type octile\nheight 3\nwidth 5\nmap\n..@..\n..@..\n..@..\n",
        encoding="ascii",
    )
    grid_map = load_movingai_map(path)

    with pytest.raises(PositionValidationError, match="not connected"):
        validate_start_positions(
            grid_map,
            (0, 1),
            (4, 1),
            require_same_component=True,
        )


def test_random_start_sampling_is_reproducible_and_valid():
    grid_map = generate_empty_map(8, 8)

    starts_a = sample_start_positions(grid_map, seed=2026)
    starts_b = sample_start_positions(grid_map, seed=2026)

    assert starts_a == starts_b
    assert starts_a[0] != starts_a[1]
    assert validate_start_positions(grid_map, *starts_a)


def test_sampling_fails_if_two_distinct_positions_are_impossible():
    grid_map = generate_empty_map(1, 1)

    with pytest.raises(PositionValidationError, match="Cannot sample"):
        sample_start_positions(
            grid_map,
            count=2,
            require_distinct=True,
        )


def test_sampling_same_component_avoids_cross_component_pair(tmp_path):
    path = tmp_path / "two_rooms.map"
    path.write_text(
        "type octile\nheight 3\nwidth 5\nmap\n..@..\n..@..\n..@..\n",
        encoding="ascii",
    )
    grid_map = load_movingai_map(path)

    starts = sample_start_positions(
        grid_map,
        seed=7,
        require_same_component=True,
        require_distinct=True,
    )

    assert grid_map.are_connected(starts[0], starts[1], connectivity=4)
