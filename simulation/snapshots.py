"""Read-only, step-bounded views over an agent's append-only private state.

The simulator's map knowledge and trajectory only grow during a run. These
views let a policy keep the same immutable snapshot semantics without copying
and sorting every known cell and every visited position at every time step.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping, Sequence, Set
from itertools import islice
from typing import Iterator, TypeVar, overload

from maps.base_map import Position
from simulation.records import CellState, ObservationCell

T = TypeVar("T")


def _position_key(position: Position) -> tuple[int, int]:
    return position[1], position[0]


class KnownMapSnapshot(Mapping[Position, CellState]):
    """Immutable mapping view that hides cells first observed after ``step``."""

    __slots__ = ("_states", "_seen_at", "_step", "_count_by_step")

    def __init__(self, states, seen_at, step: int, count_by_step):
        self._states = states
        self._seen_at = seen_at
        self._step = int(step)
        self._count_by_step = count_by_step

    def __getitem__(self, position: Position) -> CellState:
        observed_at = self._seen_at.get(position)
        if observed_at is None or observed_at > self._step:
            raise KeyError(position)
        return self._states[position]

    def get(self, position: Position, default=None):
        observed_at = self._seen_at.get(position)
        if observed_at is None or observed_at > self._step:
            return default
        return self._states.get(position, default)

    def __iter__(self) -> Iterator[Position]:
        # Sorting is intentionally deferred until a caller explicitly iterates
        # the complete map. Built-in policies use O(1) get()/known_state().
        positions = (p for p, seen in self._seen_at.items() if seen <= self._step)
        yield from sorted(positions, key=_position_key)

    def __len__(self) -> int:
        if self._step in self._count_by_step:
            return self._count_by_step[self._step]
        return sum(seen <= self._step for seen in self._seen_at.values())


class KnownCellsSnapshot(Sequence[ObservationCell]):
    __slots__ = ("_known_map",)

    def __init__(self, known_map: KnownMapSnapshot):
        self._known_map = known_map

    def __len__(self) -> int:
        return len(self._known_map)

    def __iter__(self) -> Iterator[ObservationCell]:
        for position, state in self._known_map.items():
            yield ObservationCell(position, state)

    @overload
    def __getitem__(self, index: int) -> ObservationCell: ...

    @overload
    def __getitem__(self, index: slice) -> tuple[ObservationCell, ...]: ...

    def __getitem__(self, index):
        values = tuple(iter(self))
        return values[index]


class VisitedCellsSnapshot(Set[Position]):
    """Immutable set view preserving the visited set at a particular step."""

    __slots__ = ("_visited_at", "_step", "_count_by_step")

    def __init__(self, visited_at, step: int, count_by_step):
        self._visited_at = visited_at
        self._step = int(step)
        self._count_by_step = count_by_step

    def __contains__(self, position: object) -> bool:
        observed_at = self._visited_at.get(position)
        return observed_at is not None and observed_at <= self._step

    def __iter__(self) -> Iterator[Position]:
        positions = (p for p, seen in self._visited_at.items() if seen <= self._step)
        yield from sorted(positions, key=_position_key)

    def __len__(self) -> int:
        if self._step in self._count_by_step:
            return self._count_by_step[self._step]
        return sum(seen <= self._step for seen in self._visited_at.values())


class VisitCountsSnapshot(Sequence[tuple[Position, int]]):
    """Lazy historical view of per-cell visit counts."""

    __slots__ = ("_events", "_step", "_count_by_step")

    def __init__(self, events, step: int, count_by_step):
        self._events = events
        self._step = int(step)
        self._count_by_step = count_by_step

    def __len__(self) -> int:
        if self._step in self._count_by_step:
            return self._count_by_step[self._step]
        return sum(bool(events and events[0][0] <= self._step) for events in self._events.values())

    def __iter__(self) -> Iterator[tuple[Position, int]]:
        for position in sorted(self._events, key=_position_key):
            events = self._events[position]
            index = bisect_right(events, (self._step, float("inf"))) - 1
            if index >= 0:
                yield position, events[index][1]

    @overload
    def __getitem__(self, index: int) -> tuple[Position, int]: ...

    @overload
    def __getitem__(self, index: slice) -> tuple[tuple[Position, int], ...]: ...

    def __getitem__(self, index):
        return tuple(iter(self))[index]


class TrajectorySnapshot(Sequence[Position]):
    """Read-only prefix view of an append-only trajectory list."""

    __slots__ = ("_trajectory", "_length")

    def __init__(self, trajectory: list[Position], step: int):
        self._trajectory = trajectory
        self._length = min(len(trajectory), int(step) + 1)

    def __len__(self) -> int:
        return self._length

    def __iter__(self) -> Iterator[Position]:
        yield from islice(self._trajectory, self._length)

    @overload
    def __getitem__(self, index: int) -> Position: ...

    @overload
    def __getitem__(self, index: slice) -> tuple[Position, ...]: ...

    def __getitem__(self, index):
        values = tuple(iter(self))
        return values[index]
