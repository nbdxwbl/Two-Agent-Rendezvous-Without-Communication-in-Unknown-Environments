"""Ground-truth environment with a controlled five-cell observation API."""

from __future__ import annotations

from maps.base_map import Position
from maps.grid_map import GridMap
from simulation.records import CellState, LocalObservation, ObservationCell


OBSERVATION_OFFSETS: tuple[Position, ...] = (
    (0, 0),   # center
    (0, -1),  # up
    (1, 0),   # right
    (0, 1),   # down
    (-1, 0),  # left
)


class Environment:
    """Own the complete map and expose only local observations to agents."""

    def __init__(
        self,
        grid_map: GridMap,
        *,
        map_source: str = "unknown",
        map_id: str | None = None,
    ) -> None:
        self._grid_map = grid_map
        self.map_source = map_source
        self.map_id = map_id or str(grid_map.metadata.get("name", "unnamed_map"))

    @property
    def grid_map(self) -> GridMap:
        """Ground truth for simulator, recorder, and visualization only.

        Strategy implementations never receive an Environment instance.
        """
        return self._grid_map

    @property
    def width(self) -> int:
        return self._grid_map.width

    @property
    def height(self) -> int:
        return self._grid_map.height

    def is_in_bounds(self, position: Position) -> bool:
        return self._grid_map.is_in_bounds(position)

    def cell_state(self, position: Position) -> CellState:
        if not self.is_in_bounds(position):
            return CellState.OBSTACLE
        return CellState.FREE if self._grid_map.is_free(position) else CellState.OBSTACLE

    def is_traversable(self, position: Position) -> bool:
        return self._grid_map.is_free(position)

    def are_connected(self, position_a: Position, position_b: Position) -> bool:
        return self._grid_map.are_connected(position_a, position_b, connectivity=4)

    def observe(
        self,
        position: Position,
        *,
        observer_id: str,
        step: int,
    ) -> LocalObservation:
        """Return center plus four orthogonal neighbors, treating out-of-map cells as ordinary walls."""
        if not self._grid_map.is_free(position):
            raise ValueError(f"Cannot observe from a non-traversable position: {position}")

        x, y = position
        cells = tuple(
            ObservationCell((x + dx, y + dy), self.cell_state((x + dx, y + dy)))
            for dx, dy in OBSERVATION_OFFSETS
        )
        return LocalObservation(
            observer_id=observer_id,
            step=step,
            center=position,
            cells=cells,
        )

    def metadata(self) -> dict[str, object]:
        return {
            "map_source": self.map_source,
            "map_id": self.map_id,
            **self._grid_map.summary(),
        }
