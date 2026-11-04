"""Common interface and efficient utilities for 2-D occupancy grids."""
from __future__ import annotations

from collections import deque
from typing import Literal

import numpy as np

Position = tuple[int, int]
Connectivity = Literal[4, 8]


class BaseMap:
    """Shared grid behavior. 0 = free, 1 = blocked; coordinates are (x, y)."""

    grid: np.ndarray

    @property
    def width(self) -> int:
        return int(self.grid.shape[1])

    @property
    def height(self) -> int:
        return int(self.grid.shape[0])

    @property
    def free_cell_count(self) -> int:
        # Avoid constructing a Python list of every free coordinate just to count it.
        return int(np.count_nonzero(self.grid == 0))

    @property
    def blocked_cell_count(self) -> int:
        return int(np.count_nonzero(self.grid == 1))

    def is_in_bounds(self, position: Position) -> bool:
        x, y = position
        return 0 <= x < self.width and 0 <= y < self.height

    def is_free(self, position: Position) -> bool:
        if not self.is_in_bounds(position):
            return False
        x, y = position
        return bool(self.grid[y, x] == 0)

    def free_positions(self) -> list[Position]:
        """Return free cells in row-major order, preserving the original API."""
        return [(int(x), int(y)) for y, x in np.argwhere(self.grid == 0)]

    @staticmethod
    def _neighbor_offsets(connectivity: Connectivity) -> tuple[Position, ...]:
        if connectivity == 4:
            return ((0, -1), (1, 0), (0, 1), (-1, 0))
        if connectivity == 8:
            return (
                (-1, -1), (0, -1), (1, -1),
                (-1, 0),             (1, 0),
                (-1, 1),  (0, 1),  (1, 1),
            )
        raise ValueError("connectivity must be 4 or 8.")

    def free_neighbors(
        self, position: Position, connectivity: Connectivity = 4
    ) -> list[Position]:
        if not self.is_in_bounds(position):
            raise ValueError(f"Position is outside the map: {position}")
        x, y = position
        result: list[Position] = []
        for dx, dy in self._neighbor_offsets(connectivity):
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.width and 0 <= ny < self.height and self.grid[ny, nx] == 0:
                result.append((nx, ny))
        return result

    def connected_components(
        self, connectivity: Connectivity = 4
    ) -> list[list[Position]]:
        """Find free-cell components using a compact boolean mask and integer queue.

        Component ordering and coordinate ordering remain deterministic (row-major
        start cells; breadth-first traversal), while avoiding a large set of tuples.
        """
        offsets = self._neighbor_offsets(connectivity)
        h, w = self.grid.shape
        free = self.grid == 0
        visited = np.zeros((h, w), dtype=np.bool_)
        components: list[list[Position]] = []

        for start_y in range(h):
            for start_x in range(w):
                if not free[start_y, start_x] or visited[start_y, start_x]:
                    continue
                visited[start_y, start_x] = True
                queue = deque([start_y * w + start_x])
                component: list[Position] = []
                while queue:
                    index = queue.popleft()
                    y, x = divmod(index, w)
                    component.append((x, y))
                    for dx, dy in offsets:
                        nx, ny = x + dx, y + dy
                        if (0 <= nx < w and 0 <= ny < h
                                and free[ny, nx] and not visited[ny, nx]):
                            visited[ny, nx] = True
                            queue.append(ny * w + nx)
                components.append(component)
        return components

    def are_connected(
        self, start: Position, goal: Position, connectivity: Connectivity = 4
    ) -> bool:
        """Return whether two free cells are in the same component."""
        if not self.is_free(start) or not self.is_free(goal):
            return False
        if start == goal:
            return True

        offsets = self._neighbor_offsets(connectivity)
        h, w = self.grid.shape
        visited = np.zeros((h, w), dtype=np.bool_)
        sx, sy = start
        gx, gy = goal
        visited[sy, sx] = True
        queue = deque([sy * w + sx])
        while queue:
            index = queue.popleft()
            y, x = divmod(index, w)
            for dx, dy in offsets:
                nx, ny = x + dx, y + dy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue
                if visited[ny, nx] or self.grid[ny, nx] != 0:
                    continue
                if nx == gx and ny == gy:
                    return True
                visited[ny, nx] = True
                queue.append(ny * w + nx)
        return False
