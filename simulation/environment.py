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
        self._cell_cache = {}
        self._cached_grid = None
        self._cross_cache = {}
        self._binary_terrain = type(self) is Environment and type(grid_map) is GridMap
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
        grid = self._grid_map.grid
        if grid is not self._cached_grid:
            self._cell_cache.clear()
            self._cross_cache.clear()
            self._cached_grid = grid if self._grid_map.has_immutable_storage else None
        if self._cached_grid is not None:
            # Adjacent observation crosses overlap. Reuse frozen cell records
            # within a bounded window, while timestamps stay observation-local.
            previous = self._cross_cache.get(position)
            if previous is not None:
                return LocalObservation(observer_id, step, position, previous)
            height, width = grid.shape
            cache = self._cell_cache
            if len(cache) >= 8192:
                cache.clear()
            observed = []
            for dx, dy in OBSERVATION_OFFSETS:
                neighbor = (x + dx, y + dy)
                cell = cache.get(neighbor)
                if cell is None:
                    if self._binary_terrain:
                        nx, ny = neighbor
                        free = 0 <= nx < width and 0 <= ny < height and not grid[ny, nx]
                        state = CellState.FREE if free else CellState.OBSTACLE
                    else:
                        state = self.cell_state(neighbor)
                    cell = ObservationCell(neighbor, state)
                    cache[neighbor] = cell
                observed.append(cell)
            cells = tuple(observed)
            if len(self._cross_cache) >= 2048:
                self._cross_cache.clear()
            self._cross_cache[position] = cells
        else:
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
