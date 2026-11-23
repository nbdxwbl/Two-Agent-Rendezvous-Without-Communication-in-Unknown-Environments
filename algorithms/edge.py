"""Private-map edge fallback with shortest approach and hand-following."""
from __future__ import annotations

from collections import deque
from collections.abc import Mapping as AbstractMapping, Set as AbstractSet, Sequence as AbstractSequence

try:  # NumPy acceleration is independent of the optional SciPy helpers.
    import numpy as _np
except ImportError:  # pragma: no cover - exercised on minimal installations
    _np = None

try:  # Optional SciPy raster helpers; Python/NumPy fallbacks remain available.
    from scipy.ndimage import (
        binary_dilation as _binary_dilation,
        binary_propagation as _binary_propagation,
        label as _scipy_label,
    )
except ImportError:  # pragma: no cover - exercised on minimal installations
    _binary_dilation = None
    _binary_propagation = None
    _scipy_label = None

try:  # Optional JIT for the inherently sequential contour-state walk.
    from numba import njit as _njit
except ImportError:  # pragma: no cover - pure-Python fallback remains available
    _njit = None

from algorithms.cut_dfs import CutDFS
from algorithms.directional_search import (
    ACTION_DELTAS,
    action_between,
    relative_action_order,
    wall_contact_decision,
)
from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState


_CARDINAL_ACTIONS = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)
# Numba contour states use this stable clockwise heading encoding.
_HEADING_ACTIONS = (Action.UP, Action.RIGHT, Action.DOWN, Action.LEFT)
_HEADING_DELTAS = ((0, -1), (1, 0), (0, 1), (-1, 0))
_ACTION_HEADING_INDEX = {action: index for index, action in enumerate(_HEADING_ACTIONS)}
_FOUR_CONNECTED_STRUCTURE = (
    _np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=_np.uint8)
    if _np is not None else None
)




if _njit is not None:
    @_njit(cache=True)
    def _trace_outer_face_numba(mask, origin_x, origin_y, start_x, start_y,
                                seen_generation, seen_index, position_generation,
                                position_index, states, generation, reverse_cycle):
        """Trace the same deterministic left-hand state orbit as Python.

        ``seen`` uses generation stamps so a new trace does not clear a full
        width*height*4 array. ``states`` is a reusable geometrically-grown
        output buffer. State heading indices follow UP, RIGHT, DOWN, LEFT.
        """
        height, width = mask.shape
        x = start_x - origin_x
        y = start_y - origin_y
        heading = 1  # RIGHT
        count = 0
        repeat_start = 0
        while True:
            previous = seen_generation[y, x, heading]
            if previous == generation:
                repeat_start = seen_index[y, x, heading]
                break
            if count >= states.shape[0]:
                # Signal the caller to grow the reusable state buffer and
                # retry under a fresh generation stamp.
                return -1, 0, 0
            seen_generation[y, x, heading] = generation
            seen_index[y, x, heading] = count
            # Store mask-local coordinates. This keeps the scratch arrays
            # proportional to the raster size, even when map coordinates are
            # large or negative.
            states[count, 0] = x
            states[count, 1] = y
            states[count, 2] = heading
            count += 1

            found = False
            # left, forward, right, backward
            for offset in range(4):
                action = (heading + 3 + offset) & 3
                if action == 0:       # UP
                    dx, dy = 0, -1
                elif action == 1:     # RIGHT
                    dx, dy = 1, 0
                elif action == 2:     # DOWN
                    dx, dy = 0, 1
                else:                 # LEFT
                    dx, dy = -1, 0
                nx = x + dx
                ny = y + dy
                if 0 <= nx < width and 0 <= ny < height and mask[ny, nx]:
                    x, y, heading = nx, ny, action
                    found = True
                    break
            if not found:
                repeat_start = count - 1
                break
        unique_count = 0
        if reverse_cycle:
            output_index = 0
            for i in range(count - 1, repeat_start - 1, -1):
                px = states[i, 0]
                py = states[i, 1]
                if position_generation[py, px] != generation:
                    position_generation[py, px] = generation
                    position_index[py, px] = output_index
                    unique_count += 1
                output_index += 1
        else:
            output_index = 0
            for i in range(repeat_start, count):
                px = states[i, 0]
                py = states[i, 1]
                if position_generation[py, px] != generation:
                    position_generation[py, px] = generation
                    position_index[py, px] = output_index
                    unique_count += 1
                output_index += 1
        return count, repeat_start, unique_count

    @_njit(cache=True)
    def _trace_outer_face_suffix_numba(mask, states, prefix_end,
                                       seen_generation, seen_index,
                                       position_generation, position_index,
                                       generation, reverse_cycle):
        """Retrace from the earliest changed transition, preserving its prefix."""
        height, width = mask.shape
        prefix_count = prefix_end + 1
        for i in range(prefix_count):
            x = states[i, 0]
            y = states[i, 1]
            heading = states[i, 2]
            seen_generation[y, x, heading] = generation
            seen_index[y, x, heading] = i

        x = states[prefix_end, 0]
        y = states[prefix_end, 1]
        heading = states[prefix_end, 2]
        count = prefix_count
        repeat_start = 0
        while True:
            found = False
            # left, forward, right, backward
            for offset in range(4):
                action = (heading + 3 + offset) & 3
                if action == 0:
                    dx, dy = 0, -1
                elif action == 1:
                    dx, dy = 1, 0
                elif action == 2:
                    dx, dy = 0, 1
                else:
                    dx, dy = -1, 0
                nx = x + dx
                ny = y + dy
                if 0 <= nx < width and 0 <= ny < height and mask[ny, nx]:
                    x, y, heading = nx, ny, action
                    found = True
                    break
            if not found:
                repeat_start = count - 1
                break
            previous = seen_generation[y, x, heading]
            if previous == generation:
                repeat_start = seen_index[y, x, heading]
                break
            if count >= states.shape[0]:
                return -1, 0, 0
            seen_generation[y, x, heading] = generation
            seen_index[y, x, heading] = count
            states[count, 0] = x
            states[count, 1] = y
            states[count, 2] = heading
            count += 1

        unique_count = 0
        if reverse_cycle:
            output_index = 0
            for i in range(count - 1, repeat_start - 1, -1):
                px = states[i, 0]
                py = states[i, 1]
                if position_generation[py, px] != generation:
                    position_generation[py, px] = generation
                    position_index[py, px] = output_index
                    unique_count += 1
                output_index += 1
        else:
            output_index = 0
            for i in range(repeat_start, count):
                px = states[i, 0]
                py = states[i, 1]
                if position_generation[py, px] != generation:
                    position_generation[py, px] = generation
                    position_index[py, px] = output_index
                    unique_count += 1
                output_index += 1
        return count, repeat_start, unique_count


class _RasterCycleSequence(AbstractSequence):
    """Read-only cycle sequence backed by the reusable Numba state buffer."""

    __slots__ = ("states", "start", "length", "reverse", "origin")

    def __init__(self, states, start: int, length: int, reverse: bool,
                 origin: Position = (0, 0)):
        self.states = states
        self.start = int(start)
        self.length = int(length)
        self.reverse = bool(reverse)
        self.origin = (int(origin[0]), int(origin[1]))

    def __len__(self) -> int:
        return self.length

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(self.length))]
        if index < 0:
            index += self.length
        if not 0 <= index < self.length:
            raise IndexError(index)
        state_index = (
            self.start + self.length - 1 - index
            if self.reverse else self.start + index
        )
        ox, oy = self.origin
        return (int(self.states[state_index, 0]) + ox,
                int(self.states[state_index, 1]) + oy)

    def __iter__(self):
        ox, oy = self.origin
        if self.reverse:
            return ((int(self.states[i, 0]) + ox, int(self.states[i, 1]) + oy
                     ) for i in range(self.start + self.length - 1, self.start - 1, -1))
        return ((int(self.states[i, 0]) + ox, int(self.states[i, 1]) + oy
                 ) for i in range(self.start, self.start + self.length))

    def __eq__(self, other):
        try:
            return list(self) == list(other)
        except TypeError:
            return False

    def __repr__(self) -> str:
        return repr(list(self))


class _RasterCycleIndex(AbstractMapping):
    """Dictionary-compatible first-occurrence index over a dense position map."""

    __slots__ = ("generation_map", "index_map", "generation", "count", "origin")

    def __init__(self, generation_map, index_map, generation: int, count: int,
                 origin: Position = (0, 0)):
        self.generation_map = generation_map
        self.index_map = index_map
        self.generation = int(generation)
        self.count = int(count)
        self.origin = (int(origin[0]), int(origin[1]))

    def __len__(self) -> int:
        return self.count

    def __contains__(self, position: object) -> bool:
        if not isinstance(position, tuple) or len(position) != 2:
            return False
        x, y = position
        col, row = x - self.origin[0], y - self.origin[1]
        return (
            0 <= row < self.generation_map.shape[0]
            and 0 <= col < self.generation_map.shape[1]
            and int(self.generation_map[row, col]) == self.generation
        )

    def __getitem__(self, position: Position) -> int:
        if position not in self:
            raise KeyError(position)
        col, row = position[0] - self.origin[0], position[1] - self.origin[1]
        return int(self.index_map[row, col])

    def __iter__(self):
        rows, cols = _np.nonzero(self.generation_map == self.generation)
        ox, oy = self.origin
        return ((int(x + ox), int(y + oy)) for y, x in zip(rows, cols))


class _RasterCycleStateIndex(AbstractMapping):
    """O(1) lookup from (position, incoming heading) to cycle occurrence.

    The trace scratch arrays are indexed in mask-local coordinates. For a
    right-handed cycle, the returned sequence is the reverse of the traced
    left-hand orbit, so the incoming heading is reversed as well.
    """

    __slots__ = (
        "seen_generation", "seen_index", "generation", "repeat_start",
        "count", "reverse", "origin", "states",
    )

    def __init__(self, seen_generation, seen_index, generation: int,
                 repeat_start: int, count: int, reverse: bool,
                 origin: Position, states):
        self.seen_generation = seen_generation
        self.seen_index = seen_index
        self.generation = int(generation)
        self.repeat_start = int(repeat_start)
        self.count = int(count)
        self.reverse = bool(reverse)
        self.origin = (int(origin[0]), int(origin[1]))
        self.states = states

    def __len__(self) -> int:
        return max(0, self.count - self.repeat_start)

    def _lookup(self, key):
        if not isinstance(key, tuple) or len(key) != 2:
            return None
        position, heading = key
        if (not isinstance(position, tuple) or len(position) != 2
                or heading not in _ACTION_HEADING_INDEX):
            return None
        x, y = position
        col, row = x - self.origin[0], y - self.origin[1]
        if (row < 0 or col < 0 or row >= self.seen_generation.shape[0]
                or col >= self.seen_generation.shape[1]):
            return None
        heading_index = _ACTION_HEADING_INDEX[heading]
        if self.reverse:
            # In the reversed walk, the incoming edge at the current cell is
            # the reverse of the *next* edge in the original left-hand orbit.
            # Therefore identify the original successor state, not the state
            # at the same coordinate.
            original_heading = (heading_index + 2) & 3
            dx, dy = ((0, -1), (1, 0), (0, 1), (-1, 0))[original_heading]
            next_col, next_row = col + dx, row + dy
            if (next_row < 0 or next_col < 0
                    or next_row >= self.seen_generation.shape[0]
                    or next_col >= self.seen_generation.shape[1]):
                return None
            if int(self.seen_generation[next_row, next_col, original_heading]) != self.generation:
                return None
            next_state_index = int(self.seen_index[next_row, next_col, original_heading])
            state_index = (
                self.count - 1 if next_state_index == self.repeat_start
                else next_state_index - 1
            )
            if not self.repeat_start <= state_index < self.count:
                return None
            return self.count - 1 - state_index

        if int(self.seen_generation[row, col, heading_index]) != self.generation:
            return None
        state_index = int(self.seen_index[row, col, heading_index])
        if not self.repeat_start <= state_index < self.count:
            return None
        return state_index - self.repeat_start

    def __contains__(self, key) -> bool:
        return self._lookup(key) is not None

    def __getitem__(self, key) -> int:
        value = self._lookup(key)
        if value is None:
            raise KeyError(key)
        return value

    def __iter__(self):
        ox, oy = self.origin
        for cycle_index in range(len(self)):
            state_index = (
                self.count - 1 - cycle_index
                if self.reverse else self.repeat_start + cycle_index
            )
            x = int(self.states[state_index, 0]) + ox
            y = int(self.states[state_index, 1]) + oy
            if self.reverse:
                next_state_index = (
                    self.repeat_start
                    if state_index + 1 >= self.count else state_index + 1
                )
                heading_index = (int(self.states[next_state_index, 2]) + 2) & 3
            else:
                heading_index = int(self.states[state_index, 2])
            yield ((x, y), _HEADING_ACTIONS[heading_index])


class _LazyRasterExteriorSet(AbstractSet):
    """Set-compatible exterior view; materialize the flood only if inspected.

    The production Edge decision path needs the outer-face orbit, not the
    complete exterior-water set. Tests and diagnostic callers can still read
    the exact exterior set lazily without charging every cruise decision.
    """

    __slots__ = ("mask", "origin", "_exterior")

    def __init__(self, mask, origin: Position):
        self.mask = mask
        self.origin = (origin[0] - 1, origin[1] - 1)
        self._exterior = None

    def _ensure(self):
        if self._exterior is not None:
            return
        height, width = self.mask.shape
        padded = _np.zeros((height + 2, width + 2), dtype=bool)
        padded[1:-1, 1:-1] = self.mask
        water = ~padded
        seed = _np.zeros_like(water)
        seed[0, :] = seed[-1, :] = True
        seed[:, 0] = seed[:, -1] = True
        if _binary_propagation is not None:
            self._exterior = _binary_propagation(
                seed, structure=_FOUR_CONNECTED_STRUCTURE, mask=water
            )
            return
        # Dependency-free exact fallback for diagnostics.
        exterior = _np.zeros_like(water)
        from collections import deque as _deque
        queue = _deque()
        for x in range(width + 2):
            for y in (0, height + 1):
                if water[y, x] and not exterior[y, x]:
                    exterior[y, x] = True
                    queue.append((x, y))
        for y in range(height + 2):
            for x in (0, width + 1):
                if water[y, x] and not exterior[y, x]:
                    exterior[y, x] = True
                    queue.append((x, y))
        while queue:
            x, y = queue.popleft()
            for nx, ny in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
                if (0 <= nx < width + 2 and 0 <= ny < height + 2
                        and water[ny, nx] and not exterior[ny, nx]):
                    exterior[ny, nx] = True
                    queue.append((nx, ny))
        self._exterior = exterior

    def __contains__(self, position: object) -> bool:
        if not isinstance(position, tuple) or len(position) != 2:
            return False
        x, y = position
        self._ensure()
        col, row = x - self.origin[0], y - self.origin[1]
        return (0 <= row < self._exterior.shape[0]
                and 0 <= col < self._exterior.shape[1]
                and bool(self._exterior[row, col]))

    def __len__(self) -> int:
        self._ensure()
        return int(_np.count_nonzero(self._exterior))

    def __iter__(self):
        self._ensure()
        rows, cols = _np.nonzero(self._exterior)
        ox, oy = self.origin
        return ((int(x + ox), int(y + oy)) for y, x in zip(rows, cols))


class _RasterPositionSet(AbstractSet):
    """Set-like coordinate membership over a boolean raster without expansion."""

    __slots__ = ("mask", "origin", "count")

    def __init__(self, mask, origin: Position, count: int):
        self.mask = mask
        self.origin = origin
        self.count = int(count)

    def __contains__(self, position: object) -> bool:
        if not isinstance(position, tuple) or len(position) != 2:
            return False
        x, y = position
        col, row = x - self.origin[0], y - self.origin[1]
        return (
            0 <= row < self.mask.shape[0]
            and 0 <= col < self.mask.shape[1]
            and bool(self.mask[row, col])
        )

    def __len__(self) -> int:
        return self.count

    def __iter__(self):
        if _np is None:
            return iter(())
        rows, cols = _np.nonzero(self.mask)
        ox, oy = self.origin
        return ((int(x + ox), int(y + oy)) for y, x in zip(rows, cols))


class Edge(CutDFS):
    """CutDFS followed by circulation on the private known-FREE outer face.

    Flood the complement of known FREE space from a padded exterior: walls,
    unknown cells all admit water. Only observed FREE
    cells are walkable, including those labelled PRUNED by CutDFS. Trace the
    exterior face as a directed walk, not a set of boundary cells: narrow
    corridors and articulation cells may occur multiple times on that walk.
    Opposite hands traverse the same walk in opposite directions when their
    known outer contours agree. No true-map or other-agent data is used.
    Exploration and pruning remain inherited unchanged.
    """

    name = "edge"
    VERSION = "1.3"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._edge_active = False
        self._edge_target: Position | None = None
        self._edge_path: list[Position] = []
        self._edge_following = False
        self._edge_stalled = False
        self._edge_moves = 0
        self._edge_replans = 0
        self._edge_targets_rejected: set[Position] = set()
        # The old implementation rebuilt a frozenset from every known cell
        # on every cruise decision.  Keep a private monotonic FREE index and
        # consume only the latest local observation delta instead.
        self._edge_free_signature: int | None = None  # compatibility/debug version
        self._edge_free_version = 0
        self._edge_free_cells_cache: set[Position] | None = None
        # In the production simulator every newly observed FREE cell is the
        # current position or one of its four neighbors.  Since the current
        # position is already in the private FREE map, this makes the complete
        # known-FREE set connected by construction.  Keep the proof state so
        # the perimeter builder can skip a redundant connected-component
        # labeling pass.  Synthetic/legacy observations do not get this fast
        # path unless they are backed by CutDFS's incremental cache.
        self._edge_free_connected = False
        self._edge_last_observation_step: int | None = None
        self._edge_cycle_dirty = True
        self._edge_free_mask = None
        self._edge_mask_origin: tuple[int, int] | None = None
        self._edge_mask_reallocations = 0
        self._edge_path_cursor = 0
        self._edge_cycle: list[Position] = []
        self._edge_outer_start: Position | None = None
        self._edge_cycle_first: dict[Position, int] = {}
        self._edge_cycle_state_first: dict[tuple[Position, Action], int] = {}
        self._edge_cycle_index: int | None = None
        self._edge_exterior = set()
        self._edge_reachable_cells = set()
        self._edge_trace_seen = None
        self._edge_trace_seen_index = None
        self._edge_trace_position_generation = None
        self._edge_trace_position_index = None
        self._edge_trace_states = None
        self._edge_trace_generation = 0
        self._edge_trace_count = 0
        self._edge_trace_repeat_start = 0
        self._edge_trace_origin: tuple[int, int] | None = None
        self._edge_trace_python_states = None
        self._edge_trace_overflow_retries = 0
        self._edge_trace_suffix_updates = 0
        self._edge_trace_reuse_count = 0
        self._edge_trace_last_retrace_prefix = None
        self._edge_trace_last_retrace_count = 0
        self._edge_trace_transition_checks_avoided = 0
        self._edge_trace_suffix_transition_checks = 0

    @property
    def is_complete(self) -> bool:
        # Perimeter circulation is intentionally ongoing. Completion is only
        # reported when the private map gives no safe, known edge route.
        return self._edge_stalled

    @staticmethod
    def _neighbors(position: Position):
        x, y = position
        for action in _CARDINAL_ACTIONS:
            dx, dy = ACTION_DELTAS[action]
            yield (x + dx, y + dy)

    def _choose_frontier_candidate(
        self, observation: AgentObservation, current: Position,
        candidates: list[tuple[Action, Position]],
    ) -> tuple[Action, Position]:
        """Re-align a newly encountered front wall onto the configured hand.

        Initial contact is handled by DFS. Later contact must use the same
        geometry instead of blindly taking the first DFS turn, which would
        put a front wall on the opposite side. Only eligible exploration
        candidates may be selected; reserved navigation is not intercepted.
        """
        _, alignment = wall_contact_decision(
            observation, self._heading, self.handedness
        )
        if alignment is not None:
            for candidate in candidates:
                if candidate[0] is alignment:
                    return candidate
        # DepthFirstExplorationPolicy's implementation performs the exact
        # same wall_contact_decision call and otherwise returns candidates[0].
        # Do not delegate and repeat the identical wall/neighbor inspection.
        return candidates[0]

    def _initial_edge_free_cells(self, observation: AgentObservation) -> set[Position]:
        """Initialize the edge FREE index from CutDFS's already-built cache."""
        if getattr(self, "_incremental_cache_ready", False):
            # CutDFS has already built and maintained this private set.  Edge
            # takes ownership of the same set after CutDFS returns WAIT, so a
            # second O(n) copy is unnecessary.  Once fallback is active,
            # Edge updates this set from local observations itself.
            self._edge_free_connected = observation.position in self._known_free_cells_cache
            return self._known_free_cells_cache
        self._edge_free_connected = False
        iterator = getattr(observation, "_iter_known_items", None)
        if callable(iterator):
            return {
                position for position, state in iterator()
                if state is CellState.FREE
            }
        return {
            cell.position for cell in observation.known_cells
            if cell.state is CellState.FREE
        }

    def _expand_edge_free_mask(self, position: Position) -> None:
        """Insert a FREE cell, geometrically growing the raster when needed.

        The previous exact-size expansion copied the complete mask whenever a
        newly observed cell crossed any current bound. During frontier growth
        this could cause a long sequence of near-full-array copies. Capacity is
        now doubled on the expanded axes; ordinary insertions remain O(1), and
        reallocations become logarithmic in the explored span.
        """
        if _np is None:
            return
        x, y = position
        if self._edge_free_mask is None or self._edge_mask_origin is None:
            return

        mask = self._edge_free_mask
        origin_x, origin_y = self._edge_mask_origin
        height, width = mask.shape
        min_x, max_x = origin_x, origin_x + width - 1
        min_y, max_y = origin_y, origin_y + height - 1
        if min_x <= x <= max_x and min_y <= y <= max_y:
            mask[y - origin_y, x - origin_x] = True
            return

        new_width, new_height = width, height
        new_origin_x, new_origin_y = origin_x, origin_y
        if x < min_x:
            left_growth = max(width, min_x - x)
            new_width = width + left_growth
            new_origin_x = origin_x - left_growth
        elif x > max_x:
            right_growth = max(width, x - max_x)
            new_width = width + right_growth

        if y < min_y:
            top_growth = max(height, min_y - y)
            new_height = height + top_growth
            new_origin_y = origin_y - top_growth
        elif y > max_y:
            bottom_growth = max(height, y - max_y)
            new_height = height + bottom_growth

        expanded = _np.zeros((new_height, new_width), dtype=bool)
        row_offset = origin_y - new_origin_y
        col_offset = origin_x - new_origin_x
        expanded[
            row_offset:row_offset + height,
            col_offset:col_offset + width,
        ] = mask
        expanded[y - new_origin_y, x - new_origin_x] = True
        self._edge_free_mask = expanded
        self._edge_mask_origin = (new_origin_x, new_origin_y)
        self._edge_mask_reallocations += 1
        # The production connected-component views are lightweight wrappers
        # over the raster. Keep them attached to the replacement allocation
        # when an interior FREE insertion does not require a contour retrace.
        if isinstance(self._edge_reachable_cells, _RasterPositionSet):
            self._edge_reachable_cells = _RasterPositionSet(
                expanded, (new_origin_x, new_origin_y),
                len(self._edge_free_cells_cache or ()),
            )
        if isinstance(self._edge_exterior, _LazyRasterExteriorSet):
            self._edge_exterior = _LazyRasterExteriorSet(
                expanded, (new_origin_x, new_origin_y)
            )

    def _rebuild_edge_free_mask(self) -> None:
        """Build the occupancy raster once; later FREE observations update it."""
        if _np is None or not self._edge_free_cells_cache:
            self._edge_free_mask = None
            self._edge_mask_origin = None
            return
        free = self._edge_free_cells_cache
        # Consume the Python coordinate set only once.  The previous version
        # made four Python min/max passes and two additional fromiter passes
        # over every FREE cell.  A structured fromiter keeps one pass over the
        # set; min/max and raster placement then run in compiled NumPy code.
        coordinates = _np.fromiter(
            free,
            dtype=_np.dtype([("x", _np.int32), ("y", _np.int32)]),
            count=len(free),
        )
        xs = coordinates["x"]
        ys = coordinates["y"]
        min_x, max_x = int(xs.min()), int(xs.max())
        min_y, max_y = int(ys.min()), int(ys.max())
        mask = _np.zeros((max_y - min_y + 1, max_x - min_x + 1), dtype=bool)
        mask[ys - min_y, xs - min_x] = True
        self._edge_free_mask = mask
        self._edge_mask_origin = (min_x, min_y)

    def _find_earliest_changed_trace_state(
        self, added_positions: list[Position]
    ) -> tuple[bool, int | None]:
        """Find the earliest old trace state whose successor changed.

        Returns ``(supported, index)``. A supported result with ``index=None``
        proves that every transition on the previous seed-to-cycle trace is
        unchanged, so the existing orbit can be reused exactly.
        """
        if (
            _njit is None
            or self._edge_trace_states is None
            or self._edge_trace_seen is None
            or self._edge_trace_seen_index is None
            or self._edge_trace_origin is None
            or self._edge_trace_count <= 0
            or self._edge_mask_origin != self._edge_trace_origin
            or self._edge_free_mask is None
            or self._edge_trace_seen.shape[:2] != self._edge_free_mask.shape
        ):
            return False, None

        states = self._edge_trace_states
        seen = self._edge_trace_seen
        seen_index = self._edge_trace_seen_index
        origin_x, origin_y = self._edge_trace_origin
        generation = self._edge_trace_generation
        count = self._edge_trace_count
        repeat_start = self._edge_trace_repeat_start
        free = self._edge_free_cells_cache
        added_set = set(added_positions)
        checked_states: set[tuple[Position, int]] = set()
        earliest: int | None = None

        for added in added_positions:
            for current in self._neighbors(added):
                # Newly added cells were not part of the old trace. Only
                # neighboring FREE cells can have an old outgoing transition.
                if current in added_set or current not in free:
                    continue
                col, row = current[0] - origin_x, current[1] - origin_y
                if (row < 0 or col < 0 or row >= seen.shape[0]
                        or col >= seen.shape[1]):
                    continue
                for heading_index in range(4):
                    key = (current, heading_index)
                    if key in checked_states:
                        continue
                    if int(seen[row, col, heading_index]) != generation:
                        continue
                    state_index = int(seen_index[row, col, heading_index])
                    if not 0 <= state_index < count:
                        continue
                    checked_states.add(key)

                    old_next_index = (
                        state_index + 1 if state_index + 1 < count
                        else repeat_start
                    )
                    old_next = (
                        int(states[old_next_index, 0]),
                        int(states[old_next_index, 1]),
                        int(states[old_next_index, 2]),
                    )

                    new_next = None
                    for offset in range(4):
                        action_index = (heading_index + 3 + offset) & 3
                        dx, dy = _HEADING_DELTAS[action_index]
                        target = (current[0] + dx, current[1] + dy)
                        if target in free:
                            new_next = (
                                target[0] - origin_x,
                                target[1] - origin_y,
                                action_index,
                            )
                            break
                    if new_next is not None and new_next != old_next:
                        if earliest is None or state_index < earliest:
                            earliest = state_index
        return True, earliest

    def _retrace_outer_face_suffix(self, prefix_end: int) -> bool:
        """Rebuild only the trace suffix after its earliest changed transition."""
        if (
            _njit is None
            or self._edge_free_mask is None
            or self._edge_mask_origin is None
            or self._edge_trace_states is None
            or self._edge_trace_seen is None
            or self._edge_trace_seen_index is None
            or self._edge_trace_position_generation is None
            or self._edge_trace_position_index is None
            or self._edge_trace_origin != self._edge_mask_origin
            or self._edge_trace_seen.shape[:2] != self._edge_free_mask.shape
            or not 0 <= prefix_end < self._edge_trace_count
        ):
            return False

        mask = self._edge_free_mask
        origin = self._edge_mask_origin
        states = self._edge_trace_states
        seen = self._edge_trace_seen
        seen_index = self._edge_trace_seen_index
        pos_gen = self._edge_trace_position_generation
        pos_index = self._edge_trace_position_index
        max_capacity = 4 * max(1, len(self._edge_free_cells_cache or ()))
        reverse = self.handedness == "right"

        while True:
            self._edge_trace_generation += 1
            if self._edge_trace_generation >= 2_000_000_000:
                seen.fill(0)
                pos_gen.fill(0)
                self._edge_trace_generation = 1
            count, repeat_start, unique_count = _trace_outer_face_suffix_numba(
                mask, states, prefix_end, seen, seen_index, pos_gen, pos_index,
                self._edge_trace_generation, reverse,
            )
            if count >= 0:
                break

            self._edge_trace_overflow_retries += 1
            old_capacity = states.shape[0]
            if old_capacity >= max_capacity:
                return False
            new_capacity = min(max_capacity, max(old_capacity + 1, old_capacity * 2))
            expanded_states = _np.empty((new_capacity, 3), dtype=_np.int32)
            expanded_states[:prefix_end + 1] = states[:prefix_end + 1]
            states = expanded_states
            self._edge_trace_states = states

        count = int(count)
        repeat_start = int(repeat_start)
        cycle_length = count - repeat_start
        self._edge_trace_suffix_updates += 1
        self._edge_trace_last_retrace_prefix = int(prefix_end + 1)
        self._edge_trace_last_retrace_count = int(count - prefix_end - 1)
        self._edge_trace_transition_checks_avoided += int(prefix_end + 1)
        self._edge_trace_suffix_transition_checks += int(count - prefix_end - 1)
        self._edge_trace_count = count
        self._edge_trace_repeat_start = repeat_start
        self._edge_trace_origin = origin
        self._edge_trace_python_states = None
        self._edge_cycle = _RasterCycleSequence(
            states, repeat_start, cycle_length, reverse, origin
        )
        self._edge_cycle_first = _RasterCycleIndex(
            pos_gen, pos_index, self._edge_trace_generation, unique_count, origin
        )
        self._edge_cycle_state_first = _RasterCycleStateIndex(
            seen, seen_index, self._edge_trace_generation, repeat_start,
            count, reverse, origin, states,
        )
        self._edge_cycle_index = None
        return True

    def _sync_edge_free_cells(self, observation: AgentObservation) -> None:
        """Update FREE knowledge from only the newest observation when possible.

        The physical map is static, so known FREE cells are monotonic.  During
        normal CutDFS operation its incremental cache is current at the exact
        decision where fallback activates.  Once Edge is cruising, CutDFS is
        no longer called; the latest five-cell observation is therefore the
        authoritative delta.  Lightweight external observations retain a
        compatibility full-snapshot path.
        """
        if self._edge_free_cells_cache is None:
            self._edge_free_cells_cache = self._initial_edge_free_cells(observation)
            self._rebuild_edge_free_mask()
            self._edge_free_version += 1
            self._edge_free_signature = self._edge_free_version
            self._edge_cycle_dirty = True
            latest = getattr(observation, "latest_observation", None)
            self._edge_last_observation_step = getattr(latest, "step", None)
            return

        latest = getattr(observation, "latest_observation", None)
        cells = getattr(latest, "cells", None)
        latest_step = getattr(latest, "step", None)
        if cells is not None:
            if latest_step == self._edge_last_observation_step:
                return
            changed = False
            removed = False
            was_dirty = self._edge_cycle_dirty
            old_mask = self._edge_free_mask
            old_mask_origin = self._edge_mask_origin
            added_positions: list[Position] = []
            for cell in cells:
                position = cell.position
                if cell.state is CellState.FREE:
                    if position not in self._edge_free_cells_cache:
                        # A production local observation is centered on the
                        # agent. A newly seen FREE neighbor connects directly
                        # to the already-known FREE current cell.
                        if (
                            self._edge_free_connected
                            and position != observation.position
                            and abs(position[0] - observation.position[0])
                            + abs(position[1] - observation.position[1]) != 1
                        ):
                            self._edge_free_connected = False
                        self._edge_free_cells_cache.add(position)
                        self._expand_edge_free_mask(position)
                        added_positions.append(position)
                        changed = True
                elif position in self._edge_free_cells_cache:
                    # Static simulations never reclassify a known cell. Keep
                    # compatibility with synthetic observations that do.
                    self._edge_free_cells_cache.remove(position)
                    self._edge_free_connected = False
                    changed = True
                    removed = True
            self._edge_last_observation_step = latest_step
            if changed:
                if removed:
                    self._rebuild_edge_free_mask()
                    self._edge_cycle_dirty = True
                elif added_positions:
                    if self._edge_free_connected:
                        if isinstance(self._edge_reachable_cells, _RasterPositionSet):
                            self._edge_reachable_cells.count = len(self._edge_free_cells_cache)
                        if isinstance(self._edge_exterior, _LazyRasterExteriorSet):
                            self._edge_exterior = _LazyRasterExteriorSet(
                                self._edge_free_mask, self._edge_mask_origin
                            )
                    # The deterministic contour is a finite orbit in
                    # (position, incoming-heading) state space. A newly FREE
                    # cell can only change outgoing transitions at its old
                    # FREE cardinal neighbors. Compare those local transitions
                    # against the cached trace; if one changed, retrace only
                    # from the earliest affected state and preserve the prefix.
                    mask_reallocated = (
                        self._edge_free_mask is not old_mask
                        or self._edge_mask_origin != old_mask_origin
                    )
                    if (was_dirty or not self._edge_free_connected
                            or not self._edge_cycle or not self._edge_cycle_first
                            or mask_reallocated):
                        self._edge_cycle_dirty = True
                    else:
                        # The connected fast path chooses its canonical seed
                        # by row-major minimum FREE coordinate. A newly added
                        # earlier cell changes that seed, so it requires a full
                        # trace from the new canonical start.
                        earlier_seed = (
                            self._edge_outer_start is not None
                            and any(
                                (position[1], position[0])
                                < (self._edge_outer_start[1], self._edge_outer_start[0])
                                for position in added_positions
                            )
                        )
                        if earlier_seed:
                            self._edge_cycle_dirty = True
                        else:
                            supported, earliest_changed = (
                                self._find_earliest_changed_trace_state(added_positions)
                            )
                            if supported:
                                if earliest_changed is None:
                                    self._edge_trace_reuse_count += 1
                                elif not self._retrace_outer_face_suffix(earliest_changed):
                                    self._edge_cycle_dirty = True
                            else:
                                # Dependency-free / compatibility fallback:
                                # reuse only when no existing orbit state can
                                # have a changed local successor.
                                if observation.position in self._edge_cycle_first:
                                    cycle_touched = True
                                else:
                                    cycle_touched = any(
                                        neighbor in self._edge_cycle_first
                                        for position in added_positions
                                        for neighbor in self._neighbors(position)
                                    )
                                if cycle_touched:
                                    self._edge_cycle_dirty = True
                self._edge_free_version += 1
                self._edge_free_signature = self._edge_free_version
            return

        # Compatibility fallback for observation doubles without incremental
        # LocalObservation data. The production simulator never takes this path.
        map_version = getattr(observation, "known_map_version", None)
        if map_version is not None and map_version == self._edge_last_observation_step:
            return
        iterator = getattr(observation, "_iter_known_items", None)
        if callable(iterator):
            current_free = {
                position for position, state in iterator()
                if state is CellState.FREE
            }
        else:
            current_free = {
                cell.position for cell in observation.known_cells
                if cell.state is CellState.FREE
            }
        if current_free != self._edge_free_cells_cache:
            self._edge_free_cells_cache = current_free
            self._edge_free_connected = False
            self._rebuild_edge_free_mask()
            self._edge_free_version += 1
            self._edge_free_signature = self._edge_free_version
            self._edge_cycle_dirty = True
        self._edge_last_observation_step = map_version

    def _prepare_outer_cycle(self, observation: AgentObservation) -> None:
        """Cache the directed outer-face walk of the reachable known-FREE graph.

        The FREE index is delta-maintained, so unchanged cruise decisions no
        longer sort/materialize the entire private map.  When the topology
        changes, SciPy's compiled 4-connected labeling/propagation is used if
        available; the exact original deque flood remains the fallback.
        """
        self._sync_edge_free_cells(observation)
        if not self._edge_cycle_dirty:
            return
        free = self._edge_free_cells_cache or set()
        self._edge_cycle_dirty = False
        self._edge_cycle_index = None
        self._edge_cycle = []
        self._edge_outer_start = None
        self._edge_cycle_first = {}
        self._edge_cycle_state_first = {}
        self._edge_exterior = set()
        self._edge_reachable_cells = set()
        if observation.position not in free:
            return

        if _np is not None and (
            self._edge_free_connected
            or (_scipy_label is not None and _binary_propagation is not None)
        ):
            if self._edge_free_mask is None or self._edge_mask_origin is None:
                self._rebuild_edge_free_mask()
            if self._edge_free_mask is not None and self._edge_mask_origin is not None:
                self._prepare_outer_cycle_scipy(observation.position)
                return

        self._prepare_outer_cycle_python(observation.position, free)

    def _prepare_outer_cycle_scipy(self, current_position: Position) -> None:
        """Compiled equivalent of the original two four-neighbor floods."""
        mask = self._edge_free_mask
        assert mask is not None and self._edge_mask_origin is not None
        origin_x, origin_y = self._edge_mask_origin
        height, width = mask.shape
        if self._edge_free_connected:
            # The normal simulator's observation model proves connectivity:
            # each new FREE cell is the current cell or a four-neighbor of
            # the already-known FREE current cell.  CutDFS's cache is built
            # exclusively from those observations.  Avoid labeling every
            # pixel just to rediscover the one connected component.
            reachable_mask = mask
            reachable_count = len(self._edge_free_cells_cache or ())
            # The original exterior flood is only used to select the first
            # exposed FREE cell and to populate a diagnostic set. For a
            # connected FREE component, the first row-major FREE cell lies on
            # the minimum-y row, whose north neighbor is in the padded exterior.
            # Thus it is exactly the first exposed cell; no full raster flood
            # or dilation is needed on the production path.
            flat_index = int(mask.argmax())
            if not bool(mask.flat[flat_index]):
                return
            start_y, start_x = divmod(flat_index, width)
            start = (start_x + origin_x, start_y + origin_y)
            self._edge_reachable_cells = _RasterPositionSet(
                reachable_mask, (origin_x, origin_y), reachable_count
            )
            self._edge_exterior = _LazyRasterExteriorSet(
                mask, (origin_x, origin_y)
            )
            self._trace_outer_face(start, self._edge_reachable_cells)
            return
        else:
            # Keep exact behavior for arbitrary externally supplied snapshots
            # that may contain disconnected FREE islands.
            labels, _ = _scipy_label(mask, structure=_FOUR_CONNECTED_STRUCTURE)
            current_label = int(labels[current_position[1] - origin_y,
                                       current_position[0] - origin_x])
            if current_label == 0:
                return
            reachable_mask = labels == current_label
            reachable_count = int(_np.count_nonzero(reachable_mask))

        # Pad the known-FREE bounding box by one cell. Every padded border
        # cell is outside the FREE set and seeds the unbounded exterior face.
        padded = _np.zeros((height + 2, width + 2), dtype=bool)
        padded[1:-1, 1:-1] = mask
        water_mask = ~padded
        seed = _np.zeros_like(water_mask)
        seed[0, :] = seed[-1, :] = True
        seed[:, 0] = seed[:, -1] = True
        exterior_padded = _binary_propagation(
            seed, structure=_FOUR_CONNECTED_STRUCTURE, mask=water_mask
        )
        # Dilate before cropping so the padded exterior ring exposes FREE
        # cells on the edge of the known-FREE bounding box as well.
        exposed_mask = reachable_mask & _binary_dilation(
            exterior_padded, structure=_FOUR_CONNECTED_STRUCTURE
        )[1:-1, 1:-1]
        exposed_y, exposed_x = _np.nonzero(exposed_mask)
        if exposed_x.size == 0:
            return
        # np.nonzero is row-major, exactly the original (y, x) min ordering.
        start = (int(exposed_x[0] + origin_x), int(exposed_y[0] + origin_y))

        reachable = _RasterPositionSet(
            reachable_mask, (origin_x, origin_y), reachable_count
        )
        self._edge_reachable_cells = reachable
        exterior_count = int(_np.count_nonzero(exterior_padded))
        self._edge_exterior = _RasterPositionSet(
            exterior_padded, (origin_x - 1, origin_y - 1), exterior_count
        )
        self._trace_outer_face(start, reachable)

    def _prepare_outer_cycle_python(
        self, current_position: Position, free: set[Position]
    ) -> None:
        """Dependency-free reference implementation, behavior-identical."""
        if self._edge_free_connected:
            # Same observation-model connectivity proof as the SciPy path.
            reachable = free
        else:
            reachable = {current_position}
            queue = deque(reachable)
            while queue:
                for neighbor in self._neighbors(queue.popleft()):
                    if neighbor in free and neighbor not in reachable:
                        reachable.add(neighbor)
                        queue.append(neighbor)

        min_x = min(x for x, y in free) - 1
        max_x = max(x for x, y in free) + 1
        min_y = min(y for x, y in free) - 1
        max_y = max(y for x, y in free) + 1
        exterior = {(min_x, min_y)}
        queue = deque(exterior)
        while queue:
            for neighbor in self._neighbors(queue.popleft()):
                x, y = neighbor
                if (min_x <= x <= max_x and min_y <= y <= max_y
                        and neighbor not in free and neighbor not in exterior):
                    exterior.add(neighbor)
                    queue.append(neighbor)
        self._edge_exterior = exterior
        self._edge_reachable_cells = reachable
        exposed = [p for p in reachable
                   if any(n in exterior for n in self._neighbors(p))]
        if not exposed:
            return
        start = min(exposed, key=lambda p: (p[1], p[0]))
        self._trace_outer_face(start, reachable)

    def _trace_outer_face(
        self, start: Position, reachable: set[Position]
    ) -> None:
        self._edge_outer_start = start
        self._edge_trace_count = 0
        self._edge_trace_repeat_start = 0
        self._edge_trace_origin = None
        self._edge_trace_python_states = None
        if len(reachable) == 1:
            self._edge_cycle = [start]
            self._edge_cycle_first = {start: 0}
            self._edge_cycle_state_first = {}
            return

        # The production raster view can use a JIT-compiled deterministic state
        # walk. This is the same transition rule as the Python loop below, but
        # avoids millions of Python tuple allocations and membership calls when
        # the outer contour is rebuilt repeatedly on large maps.
        if _njit is not None and isinstance(reachable, _RasterPositionSet):
            mask = reachable.mask
            origin_x, origin_y = reachable.origin
            height, width = mask.shape
            # Scratch arrays are mask-local, not absolute-coordinate arrays.
            # A new shape needs fresh generation maps; copying old stamps is
            # unnecessary because every trace uses a fresh generation id.
            seen = self._edge_trace_seen
            if seen is None or seen.shape[:2] != (height, width):
                seen = _np.zeros((height, width, 4), dtype=_np.int32)
                seen_index = _np.zeros((height, width, 4), dtype=_np.int32)
                pos_gen = _np.zeros((height, width), dtype=_np.int32)
                pos_index = _np.zeros((height, width), dtype=_np.int32)
                self._edge_trace_seen = seen
                self._edge_trace_seen_index = seen_index
                self._edge_trace_position_generation = pos_gen
                self._edge_trace_position_index = pos_index
            else:
                seen_index = self._edge_trace_seen_index
                pos_gen = self._edge_trace_position_generation
                pos_index = self._edge_trace_position_index
            max_capacity = 4 * max(1, len(reachable))
            states = self._edge_trace_states
            if states is None:
                # The outer-face orbit is usually proportional to the
                # raster perimeter, not its area. Start from a bounding-box
                # perimeter estimate and grow geometrically only when a
                # maze-like contour actually needs more states. This avoids
                # allocating O(V) state storage for a large open rectangle
                # whose orbit is only O(width + height).
                perimeter_estimate = 2 * (height + width)
                initial_capacity = min(
                    max_capacity, max(1, 64, perimeter_estimate)
                )
                states = _np.empty((initial_capacity, 3), dtype=_np.int32)
                self._edge_trace_states = states
            while True:
                self._edge_trace_generation += 1
                if self._edge_trace_generation >= 2_000_000_000:
                    seen.fill(0)
                    pos_gen.fill(0)
                    self._edge_trace_generation = 1
                count, repeat_start, unique_count = _trace_outer_face_numba(
                    mask, origin_x, origin_y, start[0], start[1],
                    seen, seen_index, pos_gen, pos_index, states,
                    self._edge_trace_generation, self.handedness == "right",
                )
                if count >= 0:
                    break
                self._edge_trace_overflow_retries += 1
                old_capacity = states.shape[0]
                if old_capacity >= max_capacity:
                    # Defensive exact fallback; 4V is the theoretical number
                    # of distinct (cell, heading) states in this graph.
                    self._prepare_outer_cycle_python(start, set(reachable))
                    return
                new_capacity = min(max_capacity, max(old_capacity + 1, old_capacity * 2))
                states = _np.empty((new_capacity, 3), dtype=_np.int32)
                self._edge_trace_states = states
            repeat_start = int(repeat_start)
            count = int(count)
            cycle_length = int(count - repeat_start)
            reverse = self.handedness == "right"
            self._edge_trace_count = count
            self._edge_trace_repeat_start = repeat_start
            self._edge_trace_origin = (origin_x, origin_y)
            self._edge_trace_python_states = None
            self._edge_cycle = _RasterCycleSequence(
                states, repeat_start, cycle_length, reverse, (origin_x, origin_y)
            )
            self._edge_cycle_first = _RasterCycleIndex(
                pos_gen, pos_index, self._edge_trace_generation, unique_count,
                (origin_x, origin_y),
            )
            self._edge_cycle_state_first = _RasterCycleStateIndex(
                seen, seen_index, self._edge_trace_generation, repeat_start,
                count, reverse, (origin_x, origin_y), states,
            )
            return

        current, heading = start, Action.RIGHT
        seen = {}
        states = []
        while (current, heading) not in seen:
            seen[current, heading] = len(states)
            states.append((current, heading))
            for action in relative_action_order(heading, "left"):
                dx, dy = ACTION_DELTAS[action]
                target = (current[0] + dx, current[1] + dy)
                if target in reachable:
                    current, heading = target, action
                    break
        self._edge_trace_count = len(states)
        self._edge_trace_repeat_start = seen[current, heading]
        self._edge_trace_origin = None
        self._edge_trace_python_states = states
        cycle_states = states[seen[current, heading]:]
        if self.handedness == "left":
            ordered_states = cycle_states
            self._edge_cycle = [position for position, _ in ordered_states]
            self._edge_cycle_state_first = {
                (position, incoming_heading): index
                for index, (position, incoming_heading) in enumerate(ordered_states)
            }
        else:
            ordered_states = list(reversed(cycle_states))
            self._edge_cycle = [position for position, _ in ordered_states]
            self._edge_cycle_state_first = {}
            for index, (position, _original_heading) in enumerate(ordered_states):
                previous_position = ordered_states[index - 1][0]
                incoming_heading = action_between(previous_position, position)
                self._edge_cycle_state_first[(position, incoming_heading)] = index
        for index, position in enumerate(self._edge_cycle):
            self._edge_cycle_first.setdefault(position, index)

    def _has_observed_outer_boundary(
        self, observation: AgentObservation, position: Position
    ) -> bool:
        """Compatibility helper: membership in the flood-derived outer walk."""
        self._prepare_outer_cycle(observation)
        return position in self._edge_cycle_first

    def _nearest_observed_edge_target(
        self, observation: AgentObservation, current: Position,
    ) -> tuple[Position, list[Position]] | None:
        """Find the first perimeter cell in the original deterministic BFS order.

        The former helper built the entire BFS tree even though it only used
        the first perimeter target in visit order. This target-terminating BFS
        preserves the exact L-F-R-B / R-F-L-B tie order and stops on discovery
        of the first dequeued perimeter target.
        """
        self._prepare_outer_cycle(observation)
        perimeter = self._edge_cycle_first
        free = self._edge_free_cells_cache or set()
        if current not in free or not perimeter:
            return None

        queue = deque([current])
        parent: dict[Position, Position | None] = {current: None}
        deltas = tuple(
            ACTION_DELTAS[action]
            for action in relative_action_order(self._heading, self.handedness)
        )
        target: Position | None = None
        while queue:
            position = queue.popleft()
            if position in perimeter:
                target = position
                break
            x, y = position
            for dx, dy in deltas:
                neighbor = (x + dx, y + dy)
                if neighbor in parent or neighbor not in free:
                    continue
                parent[neighbor] = position
                queue.append(neighbor)
        if target is None:
            return None

        path = [target]
        while parent[path[-1]] is not None:
            path.append(parent[path[-1]])  # type: ignore[arg-type]
        path.reverse()
        return target, path

    def _edge_action_from_current(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        self._prepare_outer_cycle(observation)
        cycle = self._edge_cycle
        if current not in self._edge_cycle_first:
            return None
        if len(cycle) == 1:
            return Action.WAIT
        index = self._edge_cycle_index
        # The cursor is authoritative during an uninterrupted cruise. Only
        # resolve (position, incoming heading) when attaching/re-attaching to
        # the cycle; doing a dense state lookup on every normal step would add
        # avoidable NumPy scalar indexing to the hot path.
        if index is None or not 0 <= index < len(cycle) or cycle[index] != current:
            state_index = self._edge_cycle_state_first.get((current, self._heading))
            index = (
                state_index if state_index is not None
                else self._edge_cycle_first[current]
            )
        next_index = (index + 1) % len(cycle)
        target = cycle[next_index]
        # Recover safely if an external executor did not perform the last move.
        # The index is an occurrence in the contour, not just a cell coordinate.
        self._edge_cycle_index = next_index
        return action_between(current, target)

    def _advance_to_edge_target(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        """Follow the reserved shortest BFS route to the selected edge cell."""
        path = self._edge_path
        cursor = self._edge_path_cursor
        if path and cursor < len(path) and path[cursor] != current:
            if cursor + 1 < len(path) and path[cursor + 1] == current:
                cursor += 1
            else:
                try:
                    cursor = path.index(current)
                except ValueError:
                    path = []
                    cursor = 0

        if (len(path) - cursor < 2
                or observation.known_state(path[cursor + 1]) is not CellState.FREE):
            self._edge_replans += 1
            planned = self._nearest_observed_edge_target(observation, current)
            if planned is None:
                self._edge_stalled = True
                return Action.WAIT
            self._edge_target, path = planned
            self._edge_path = path
            cursor = 0
            if len(path) < 2:
                self._edge_path_cursor = cursor
                self._edge_following = True
                return None

        self._edge_path = path
        self._edge_path_cursor = cursor
        action = action_between(current, path[cursor + 1])
        self._heading = action
        self._edge_moves += 1
        return action

    def _activate_edge_fallback(
        self, observation: AgentObservation
    ) -> Action:
        self._edge_active = True
        current = observation.position
        planned = self._nearest_observed_edge_target(observation, current)
        if planned is None:
            # No reachable known-FREE contour is available.
            self._edge_stalled = True
            return Action.WAIT
        self._edge_target, self._edge_path = planned
        self._edge_path_cursor = 0
        if len(self._edge_path) > 1:
            return self._advance_to_edge_target(observation, current) or Action.WAIT
        self._edge_following = True
        return Action.WAIT  # replaced by perimeter action in select_action

    def select_action(self, observation: AgentObservation) -> Action:
        self._physical_observation = observation
        if self._edge_stalled:
            return Action.WAIT

        current = observation.position
        if not self._edge_active:
            action = super().select_action(observation)
            if action is not Action.WAIT:
                return action
            activation_action = self._activate_edge_fallback(observation)
            if activation_action is not Action.WAIT:
                return activation_action
            if self._edge_stalled:
                return Action.WAIT

        if not self._edge_following:
            if current != self._edge_target:
                action = self._advance_to_edge_target(observation, current)
                if action is not None:
                    return action
            self._edge_following = True

        action = self._edge_action_from_current(observation, current)
        if action is not None:
            if action is not Action.WAIT:
                self._heading = action
                self._edge_moves += 1
            return action

        # New observations may change the outer contour. Rejoin it by BFS
        # if the current cell is no longer on the cached exterior walk.
        self._edge_targets_rejected.add(current)
        planned = self._nearest_observed_edge_target(observation, current)
        if planned is not None:
            target, path = planned
            if target != current and len(path) > 1:
                self._edge_target = target
                self._edge_path = path
                self._edge_path_cursor = 0
                self._edge_following = False
                self._edge_replans += 1
                return self._advance_to_edge_target(observation, current) or Action.WAIT

        self._edge_stalled = True
        return Action.WAIT

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update(
            algorithm=self.name,
            version=self.VERSION,
            edge_base_policy="inherits_cut_dfs_backtracking_unchanged",
            edge_activation_policy="activate_only_after_inherited_cut_dfs_returns_wait",
            edge_active=self._edge_active,
            edge_free_cache_policy=(
                "reuse_cut_incremental_free_set_by_reference_after_cut_completion;"
                "local_observation_delta_updates_the_shared_private_set"
            ),
            edge_free_connectivity_fast_path=(
                "known_free_set_is_four_connected_by_center_plus_cardinal_observation_invariant;"
                "external_snapshots_use_exact_component_labeling"
            ),
            edge_mask_build_policy="single_pass_structured_coordinate_ingest_then_vectorized_bounds_and_rasterization",
            edge_mask_growth_policy="geometric_capacity_doubling_on_bound_crossing",
            edge_mask_reallocations=self._edge_mask_reallocations,
            edge_trace_state_capacity=(
                0 if self._edge_trace_states is None else int(self._edge_trace_states.shape[0])
            ),
            edge_trace_overflow_retries=self._edge_trace_overflow_retries,
            edge_trace_suffix_updates=self._edge_trace_suffix_updates,
            edge_trace_reuse_count=self._edge_trace_reuse_count,
            edge_trace_last_retrace_prefix=self._edge_trace_last_retrace_prefix,
            edge_trace_last_retrace_count=self._edge_trace_last_retrace_count,
            edge_trace_transition_checks_avoided=self._edge_trace_transition_checks_avoided,
            edge_trace_suffix_transition_checks=self._edge_trace_suffix_transition_checks,
            edge_cycle_invalidation_policy="compare_local_successors_then_retrace_from_earliest_changed_trace_state",
            edge_cycle_reentry_policy="match_position_and_incoming_heading_before_position_only_fallback",
            edge_target=self._edge_target,
            edge_following=self._edge_following,
            edge_stalled=self._edge_stalled,
            edge_moves=self._edge_moves,
            edge_replans=self._edge_replans,
            fallback_rule=(
                "bfs_to_nearest_reachable_exterior_face_cell;"
                "follow_closed_outer_face_walk_with_configured_handedness"
            ),
            perimeter_information_scope="private_known_free_graph_with_exterior_flood_through_walls_and_unknown",
            no_observed_boundary_behavior="use_exterior_flood_without_requiring_boundary_markers",
        )
        return config
