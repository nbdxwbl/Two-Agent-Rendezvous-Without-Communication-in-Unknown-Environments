"""Common interface and grid utilities for two-dimensional maps."""

from __future__ import annotations

from collections import deque
from typing import Literal

Position = tuple[int, int]
Connectivity = Literal[4, 8]


class BaseMap:
    """Shared behavior for a two-dimensional occupancy map.

    Subclasses provide a 2-D ``grid`` array:
        0 = free / traversable
        1 = blocked / obstacle

    Coordinates use (x, y), while array indexing uses grid[y, x].
    """

    grid: object

    @property
    def width(self) -> int:
        return int(self.grid.shape[1])

    @property
    def height(self) -> int:
        return int(self.grid.shape[0])

    @property
    def free_cell_count(self) -> int:
        return len(self.free_positions())

    @property
    def blocked_cell_count(self) -> int:
        return self.width * self.height - self.free_cell_count

    def is_in_bounds(self, position: Position) -> bool:
        """Return whether (x, y) lies inside the map."""
        x, y = position
        return 0 <= x < self.width and 0 <= y < self.height

    def is_free(self, position: Position) -> bool:
        """Return whether a coordinate is in bounds and traversable."""
        if not self.is_in_bounds(position):
            return False
        x, y = position
        return int(self.grid[y, x]) == 0

    def free_positions(self) -> list[Position]:
        """Return all free cells in row-major order."""
        return [
            (x, y)
            for y in range(self.height)
            for x in range(self.width)
            if int(self.grid[y, x]) == 0
        ]

    @staticmethod
    def _neighbor_offsets(connectivity: Connectivity) -> tuple[Position, ...]:
        if connectivity == 4:
            return ((0, -1), (1, 0), (0, 1), (-1, 0))
        if connectivity == 8:
            return (
                (-1, -1), (0, -1), (1, -1),
                (-1, 0),           (1, 0),
                (-1, 1),  (0, 1),  (1, 1),
            )
        raise ValueError("connectivity must be 4 or 8.")

    def free_neighbors(
        self,
        position: Position,
        connectivity: Connectivity = 4,
    ) -> list[Position]:
        """Return in-bounds free neighboring cells.

        For 8-connectivity, diagonal corner-cutting rules are not applied.
        """
        if not self.is_in_bounds(position):
            raise ValueError(f"Position is outside the map: {position}")

        x, y = position
        neighbors = []
        for dx, dy in self._neighbor_offsets(connectivity):
            candidate = (x + dx, y + dy)
            if self.is_free(candidate):
                neighbors.append(candidate)
        return neighbors

    def connected_components(
        self,
        connectivity: Connectivity = 4,
    ) -> list[list[Position]]:
        """Find connected components among free cells."""
        unseen = set(self.free_positions())
        components: list[list[Position]] = []

        while unseen:
            start = min(unseen, key=lambda p: (p[1], p[0]))
            unseen.remove(start)
            queue = deque([start])
            component: list[Position] = []

            while queue:
                current = queue.popleft()
                component.append(current)
                for neighbor in self.free_neighbors(current, connectivity):
                    if neighbor in unseen:
                        unseen.remove(neighbor)
                        queue.append(neighbor)

            components.append(component)

        return components

    def are_connected(
        self,
        start: Position,
        goal: Position,
        connectivity: Connectivity = 4,
    ) -> bool:
        """Return whether two free cells belong to the same component."""
        if not self.is_free(start) or not self.is_free(goal):
            return False
        if start == goal:
            return True

        visited = {start}
        queue = deque([start])

        while queue:
            current = queue.popleft()
            for neighbor in self.free_neighbors(current, connectivity):
                if neighbor == goal:
                    return True
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        return False
