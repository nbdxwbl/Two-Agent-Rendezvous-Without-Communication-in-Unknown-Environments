"""Read-only, step-bounded views over an agent's append-only private state.

The simulator's map knowledge and trajectory only grow during a run. These
views let a policy keep the same immutable snapshot semantics without copying
and sorting every known cell and every visited position at every time step.
"""

from __future__ import annotations

from array import array
from bisect import bisect_right
from collections.abc import Mapping, Sequence, Set
from itertools import islice
from typing import Iterator, TypeVar, overload

from maps.base_map import Position
from simulation.records import CellState, ObservationCell

T = TypeVar("T")


class StepCountIndex:
    """Sparse append-only index of a count that changes at selected steps.

    The previous implementation stored one dictionary entry per simulation
    step, even when the number of known or visited cells did not change. This
    index stores only change points while preserving O(log n) historical
    lookups for immutable decision snapshots.
    """

    __slots__ = ("_steps", "_counts")

    def __init__(self, initial: tuple[int, int] | None = None) -> None:
        self._steps: list[int] = []
        self._counts: list[int] = []
        if initial is not None:
            self.append(*initial)

    def append(self, step: int, count: int) -> None:
        step = int(step)
        count = int(count)
        if self._steps:
            last_step = self._steps[-1]
            last_count = self._counts[-1]
            if step < last_step:
                raise ValueError("StepCountIndex steps must be non-decreasing.")
            if step == last_step:
                self._counts[-1] = count
                return
            if count == last_count:
                return
        self._steps.append(step)
        self._counts.append(count)

    def at_or_before(self, step: int, default: int = 0) -> int:
        index = bisect_right(self._steps, int(step)) - 1
        return self._counts[index] if index >= 0 else int(default)

    def __len__(self) -> int:
        return len(self._steps)


def _count_at_step(index, step: int) -> int | None:
    """Read either the compact index or a legacy step->count mapping."""
    lookup = getattr(index, "at_or_before", None)
    if callable(lookup):
        return int(lookup(step))
    try:
        if step in index:
            return int(index[step])
    except (TypeError, KeyError):
        return None
    return None


class PackedVisitEvents(Sequence[tuple[int, int]]):
    """Compact step/count event series for frequently revisited cells."""

    __slots__ = ("_steps", "_counts")

    def __init__(self, events=()) -> None:
        self._steps = array("q")
        self._counts = array("q")
        for event in events:
            self.append(event)

    def append(self, event: tuple[int, int]) -> None:
        step, count = event
        self._steps.append(int(step))
        self._counts.append(int(count))

    def __len__(self) -> int:
        return len(self._steps)

    def __iter__(self) -> Iterator[tuple[int, int]]:
        return iter(zip(self._steps, self._counts))

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[item] for item in range(*index.indices(len(self))))
        if index < 0:
            index += len(self)
        if index < 0 or index >= len(self):
            raise IndexError("visit event index out of range")
        return (self._steps[index], self._counts[index])


class PackedTrajectory(Sequence[Position]):
    """Compact mutable trajectory storing signed 64-bit x/y coordinates.

    Used only when in-memory history retention is disabled. It keeps the
    sequence/append interface needed by observations and legacy diagnostics,
    but avoids one Python tuple object per simulation step.
    """

    __slots__ = ("_coordinates",)

    def __init__(self, positions=()) -> None:
        self._coordinates = array("q")
        for position in positions:
            self.append(position)

    def append(self, position: Position) -> None:
        x, y = position
        self._coordinates.extend((int(x), int(y)))

    def __len__(self) -> int:
        return len(self._coordinates) // 2

    def __iter__(self) -> Iterator[Position]:
        coordinates = self._coordinates
        for index in range(0, len(coordinates), 2):
            yield (coordinates[index], coordinates[index + 1])

    def __getitem__(self, index):
        length = len(self)
        if isinstance(index, slice):
            return tuple(self[item] for item in range(*index.indices(length)))
        if index < 0:
            index += length
        if index < 0 or index >= length:
            raise IndexError("trajectory index out of range")
        offset = index * 2
        return (self._coordinates[offset], self._coordinates[offset + 1])

    def __eq__(self, other) -> bool:
        try:
            if len(other) != len(self):
                return False
            return all(left == right for left, right in zip(self, other))
        except (TypeError, AttributeError):
            return False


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

    def iter_items_unsorted(self) -> Iterator[tuple[Position, CellState]]:
        """Iterate visible map entries without sorting.

        The public Mapping iterator remains deterministic and row-major. Internal
        algorithms that only build sets/masks do not need that ordering and can
        avoid sorting the entire accumulated map on every decision.
        """
        states = self._states
        step = self._step
        for position, seen in self._seen_at.items():
            if seen <= step:
                yield position, states[position]

    def __iter__(self) -> Iterator[Position]:
        # Preserve the deterministic public mapping order.
        positions = (p for p, seen in self._seen_at.items() if seen <= self._step)
        yield from sorted(positions, key=_position_key)

    def __len__(self) -> int:
        count = _count_at_step(self._count_by_step, self._step)
        if count is not None:
            return count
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
        count = _count_at_step(self._count_by_step, self._step)
        if count is not None:
            return count
        return sum(seen <= self._step for seen in self._visited_at.values())


class VisitCountsSnapshot(Sequence[tuple[Position, int]]):
    """Lazy historical view of per-cell visit counts."""

    __slots__ = ("_events", "_step", "_count_by_step")

    def __init__(self, events, step: int, count_by_step):
        self._events = events
        self._step = int(step)
        self._count_by_step = count_by_step

    def __len__(self) -> int:
        count = _count_at_step(self._count_by_step, self._step)
        if count is not None:
            return count
        return sum(
            events <= self._step if isinstance(events, int)
            else bool(events and events[0][0] <= self._step)
            for events in self._events.values()
        )

    def __iter__(self) -> Iterator[tuple[Position, int]]:
        for position in sorted(self._events, key=_position_key):
            events = self._events[position]
            if isinstance(events, int):
                if events <= self._step:
                    yield position, 1
                continue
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
    """Read-only prefix view of an append-only trajectory sequence."""

    __slots__ = ("_trajectory", "_length")

    def __init__(self, trajectory: Sequence[Position], step: int):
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
        if isinstance(index, slice):
            return tuple(self._trajectory[item] for item in range(*index.indices(self._length)))
        if index < 0:
            index += self._length
        if index < 0 or index >= self._length:
            raise IndexError("trajectory snapshot index out of range")
        return self._trajectory[index]
