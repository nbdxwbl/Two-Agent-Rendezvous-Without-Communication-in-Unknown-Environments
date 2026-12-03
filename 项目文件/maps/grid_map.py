"""Unified binary occupancy-grid representation."""

from __future__ import annotations

from array import array
from collections import deque
import copy
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
from typing import Any

import numpy as np

from maps.base_map import BaseMap, Connectivity, Position


@dataclass
class GridMap(BaseMap):
    """A binary 2-D occupancy grid.

    Values:
        0: free / traversable
        1: blocked / obstacle

    Coordinates are (x, y), while NumPy indexing is grid[y, x].

    Read-only instances cache connected-component information and the
    normalized fingerprint. Mutable instances deliberately do not cache
    derived data, so direct edits to ``grid`` cannot leave stale results.
    """

    grid: np.ndarray
    metadata: dict[str, Any] = field(default_factory=dict)
    source_path: Path | None = None
    _component_cache: dict[int, tuple[tuple[np.ndarray, ...], np.ndarray]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        array = np.asarray(self.grid)

        if array.ndim != 2:
            raise ValueError(
                f"GridMap requires a 2-D array; received {array.ndim}-D data."
            )
        if array.shape[0] == 0 or array.shape[1] == 0:
            raise ValueError("GridMap cannot have zero width or zero height.")
        if not np.isin(array, (0, 1)).all():
            raise ValueError("GridMap values must be binary: 0 (free) or 1 (blocked).")

        self.grid = array.astype(np.uint8, copy=True)
        self.metadata = dict(self.metadata)
        self._component_cache.clear()
        self._fingerprint_cache = None

        if self.source_path is not None:
            self.source_path = Path(self.source_path)

    @property
    def has_immutable_storage(self) -> bool:
        """Whether the array ultimately rests on an immutable ``bytes`` buffer."""
        if self.grid.flags.writeable:
            return False
        base: Any = self.grid
        while isinstance(base, np.ndarray) and base.base is not None:
            base = base.base
        return isinstance(base, bytes)

    def immutable_copy(self) -> "GridMap":
        """Return an independent GridMap backed by immutable bytes.

        The source grid is copied once into a bytes buffer; the NumPy array is
        a zero-copy view over that buffer. Derived caches start empty.
        """
        clone = copy.copy(self)
        payload = self.grid.tobytes(order="C")
        clone.grid = np.frombuffer(payload, dtype=np.uint8).reshape(self.height, self.width)
        clone.metadata = dict(self.metadata)
        clone._component_cache = {}
        clone._fingerprint_cache = None
        return clone

    def shared_immutable_view(self) -> "GridMap":
        """Return a metadata-independent view sharing immutable grid/cache data."""
        if not self.has_immutable_storage:
            raise ValueError("shared_immutable_view requires bytes-backed immutable grid storage")
        clone = copy.copy(self)
        clone.metadata = dict(self.metadata)
        return clone

    @property
    def fingerprint(self) -> str:
        """SHA-256 of the normalized grid, cached only while the grid is read-only."""
        if self.has_immutable_storage and self._fingerprint_cache is not None:
            return self._fingerprint_cache
        header = f"{self.width}x{self.height}:".encode("ascii")
        digest = hashlib.sha256(header + self.grid.tobytes(order="C")).hexdigest()
        if self.has_immutable_storage:
            self._fingerprint_cache = digest
        return digest

    def _build_component_data(
        self, connectivity: Connectivity
    ) -> tuple[tuple[np.ndarray, ...], np.ndarray]:
        """Build BFS-ordered flat-index groups and a compact label grid."""
        offsets = self._neighbor_offsets(connectivity)
        h, w = self.grid.shape
        # An occupied sentinel border removes coordinate/bounds checks from
        # the BFS loop. Byte indexing avoids allocating NumPy scalar objects.
        stride = w + 2
        occupied = bytearray(np.pad(self.grid, 1, constant_values=1).tobytes())
        neighbor_steps = tuple(dy * stride + dx for dx, dy in offsets)
        labels = np.zeros(h * w, dtype=np.int32)
        components: list[np.ndarray] = []
        index_dtype = np.int32 if h * w <= np.iinfo(np.int32).max else np.int64

        for y in range(h):
            row_start = (y + 1) * stride + 1
            for start in range(row_start, row_start + w):
                if occupied[start]:
                    continue
                occupied[start] = 1
                queue = deque([start])
                group = array("q" if h * stride + w + 2 >= 2**31 else "i")
                while queue:
                    cell = queue.popleft()
                    group.append(cell)
                    for offset in neighbor_steps:
                        neighbor = cell + offset
                        if not occupied[neighbor]:
                            occupied[neighbor] = 1
                            queue.append(neighbor)
                # Translate padded indices in bulk, preserving BFS order.
                padded = np.asarray(group)
                flat = ((padded // stride - 1) * w + padded % stride - 1).astype(index_dtype)
                labels[flat] = len(components) + 1
                components.append(np.frombuffer(flat.tobytes(), dtype=index_dtype))

        immutable_labels = np.frombuffer(labels.tobytes(), dtype=np.int32).reshape(h, w)
        return tuple(components), immutable_labels

    def connected_component_index_groups(
        self, connectivity: Connectivity = 4
    ) -> tuple[np.ndarray, ...]:
        """Return BFS-ordered flat-index groups.

        The arrays are immutable and compact (normally int32). Read-only maps
        cache these groups together with a component-label grid; mutable maps
        recompute them so direct grid edits are always observed.
        """
        if connectivity not in (4, 8):
            raise ValueError("connectivity must be 4 or 8.")
        key = int(connectivity)
        if self.has_immutable_storage and key in self._component_cache:
            return self._component_cache[key][0]
        groups, labels = self._build_component_data(connectivity)
        if self.has_immutable_storage:
            self._component_cache[key] = (groups, labels)
        return groups

    def connected_component_groups(
        self, connectivity: Connectivity = 4
    ) -> tuple[tuple[Position, ...], ...]:
        """Return immutable component groups in deterministic BFS order."""
        return tuple(
            tuple((int(index % self.width), int(index // self.width)) for index in group)
            for group in self.connected_component_index_groups(connectivity)
        )

    def connected_components(
        self, connectivity: Connectivity = 4
    ) -> list[list[Position]]:
        """Find free-cell components in deterministic row-major/BFS order."""
        return [list(group) for group in self.connected_component_groups(connectivity)]

    def component_info(
        self, position: Position, connectivity: Connectivity = 4
    ) -> tuple[int, int]:
        """Return ``(component_label, component_size)`` for a free cell.

        Label zero and size zero indicate a blocked or out-of-bounds cell.
        Read-only maps reuse a compact cached label grid. Mutable maps build
        a fresh label grid for every query so direct edits cannot go stale.
        """
        if connectivity not in (4, 8):
            raise ValueError("connectivity must be 4 or 8.")
        if not self.is_free(position):
            return 0, 0
        x, y = position
        if self.has_immutable_storage:
            groups = self.connected_component_index_groups(connectivity)
            labels = self._component_cache[int(connectivity)][1]
            label = int(labels[y, x])
            return label, int(groups[label - 1].size) if label else 0

        groups, labels = self._build_component_data(connectivity)
        label = int(labels[y, x])
        return label, len(groups[label - 1]) if label else 0

    def are_connected(
        self, start: Position, goal: Position, connectivity: Connectivity = 4
    ) -> bool:
        """Return whether two free cells share a component.

        Read-only maps use cached component labels after the first query.
        Mutable maps retain the base implementation's early-exit BFS so edits
        are always observed and one-off queries do not label the whole map.
        """
        if not self.is_free(start) or not self.is_free(goal):
            return False
        if connectivity not in (4, 8):
            raise ValueError("connectivity must be 4 or 8.")
        if start == goal:
            return True
        if self.has_immutable_storage:
            label_a, _ = self.component_info(start, connectivity)
            label_b, _ = self.component_info(goal, connectivity)
            return label_a != 0 and label_a == label_b
        return super().are_connected(start, goal, connectivity)

    def to_ascii_rows(self) -> list[str]:
        """Convert the binary grid to Moving AI-style ASCII rows."""
        return [
            "".join("." if int(value) == 0 else "@" for value in row)
            for row in self.grid
        ]

    def summary(self) -> dict[str, Any]:
        """Return basic, JSON-friendly map statistics."""
        total = self.width * self.height
        free = self.free_cell_count
        blocked = total - free
        component_count = len(self.connected_component_index_groups(4))
        return {
            "width": self.width,
            "height": self.height,
            "total_cells": total,
            "free_cells": free,
            "blocked_cells": blocked,
            "obstacle_ratio": blocked / total,
            "connected_components_4": component_count,
            "fully_connected_4": component_count <= 1,
        }
