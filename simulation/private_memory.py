"""Compact, insertion-ordered storage for a static agent's observed terrain."""

from array import array
from collections.abc import Mapping
from simulation.records import CellState


_STATES = (None, CellState.FREE, CellState.OBSTACLE)


class ObservedTerrain(Mapping):
    """Allocate 256-byte row segments on demand, using only observed coordinates."""

    def __init__(self):
        self._rows = {}
        self._order = array("q")
        self.free_count = 0

    def get(self, position, default=None):
        x, y = position
        row = self._rows.get((y, x >> 8))
        if row is None:
            return default
        value = row[x & 255]
        return _STATES[value] if value else default

    def __getitem__(self, position):
        value = self.get(position)
        if value is None:
            raise KeyError(position)
        return value

    def __len__(self):
        return len(self._order) // 2

    def __iter__(self):
        coords = iter(self._order)
        return zip(coords, coords)

    @classmethod
    def from_known_map(cls, known):
        terrain = cls()
        for (x, y), state in known.items():
            key = y, x >> 8
            row = terrain._rows.get(key)
            if row is None:
                row = terrain._rows[key] = bytearray(256)
            free = state is CellState.FREE
            row[x & 255] = 1 if free else 2
            terrain.free_count += free
            terrain._order.extend((x, y))
        return terrain

    def observe(self, cells):
        added = []
        for cell in cells:
            x, y = cell.position
            key = (y, x >> 8)
            row = self._rows.get(key)
            if row is None:
                row = self._rows[key] = bytearray(256)
            offset = x & 255
            if row[offset]:
                continue
            free = cell.state is CellState.FREE
            row[offset] = 1 if free else 2
            self.free_count += free
            self._order.extend(cell.position)
            added.append(cell)
        return added
