"""Go-style zero-liberty pruning DFS with shortest known-map evacuation.

The original shortest-backtracking DFS is retained. The pruning layer uses a
single exterior flood-fill over the cumulative observation footprint: cells
that cannot connect to the unobserved exterior are captured, together with
known-FREE unvisited fringe cells that have no exterior unknown neighbor.
PRUNED is an exploration label, not a physical obstacle; known-FREE PRUNED
cells remain available to BFS transit.
"""
from __future__ import annotations

from bisect import insort
from collections import deque
from typing import Any

try:  # NumPy acceleration is independent of the optional SciPy helper.
    import numpy as _np
except ImportError:  # pragma: no cover - exercised on minimal installations
    _np = None

try:  # Optional SciPy connected-component accelerator.
    from scipy.ndimage import label as _scipy_label
except ImportError:  # pragma: no cover - exercised on minimal installations
    _scipy_label = None

try:  # Optional JIT for repeated exact shortest-path replanning.
    from numba import njit as _njit
except ImportError:  # pragma: no cover - pure-Python BFS remains the reference
    _njit = None

if _njit is not None:
    @_njit(cache=True)
    def _known_free_bfs_path_numba(
        free_mask, width, height, origin_x, origin_y,
        start_x, start_y, goal_x, goal_y, dxs, dys,
        queue, parent, seen, path_buffer, generation,
    ):
        """Exact FIFO BFS, stopping at first goal discovery in supplied order."""
        sx, sy = start_x - origin_x, start_y - origin_y
        gx, gy = goal_x - origin_x, goal_y - origin_y
        if sx < 0 or sy < 0 or gx < 0 or gy < 0 or sx >= width or gx >= width or sy >= height or gy >= height:
            return 0
        start_id, goal_id = sy * width + sx, gy * width + gx
        if not free_mask[start_id] or not free_mask[goal_id]:
            return 0
        if start_id == goal_id:
            path_buffer[0] = start_id
            return 1
        queue[0] = start_id
        seen[start_id] = generation
        parent[start_id] = -1
        head, tail = 0, 1
        while head < tail:
            current_id = queue[head]
            head += 1
            cy, cx = current_id // width, current_id % width
            for direction in range(4):
                nx, ny = cx + dxs[direction], cy + dys[direction]
                if nx < 0 or ny < 0 or nx >= width or ny >= height:
                    continue
                neighbor_id = ny * width + nx
                if not free_mask[neighbor_id] or seen[neighbor_id] == generation:
                    continue
                seen[neighbor_id] = generation
                parent[neighbor_id] = current_id
                if neighbor_id == goal_id:
                    length, cursor = 0, goal_id
                    while cursor != start_id:
                        path_buffer[length] = cursor
                        length += 1
                        cursor = parent[cursor]
                    path_buffer[length] = start_id
                    return length + 1
                queue[tail] = neighbor_id
                tail += 1
        return 0


_FOUR_CONNECTED_STRUCTURE = (
    _np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=_np.uint8)
    if _np is not None else None
)

from maps.base_map import Position
from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS
from algorithms.directional_search import (
    ACTION_DELTAS,
    action_between,
    is_known_frontier,
    relative_action_order,
    known_free_shortest_path,
    reconstruct_known_map_path,
)
from simulation.records import Action, AgentObservation, CellState


class _PrunedObservationView:
    """Exploration view that hides PRUNED targets without falsifying FREE cells.

    A PRUNED known-FREE cell keeps its physical state and remains traversable
    by navigation. ``has_visited`` is widened only for exploration selection,
    so the ordinary DFS does not choose it as a new branch. Unknown PRUNED
    cells are hidden from frontier detection because they are no longer valid
    exploration targets.
    """

    def __init__(self, observation: AgentObservation, pruned: set[Position]):
        self._observation = observation
        self._pruned = pruned

    def __getattr__(self, name: str) -> Any:
        return getattr(self._observation, name)

    def known_state(self, position: Position):
        # Always preserve the physical state. Pruning is exposed separately so
        # wall sensing never mistakes a virtual pruning label for a real wall.
        return self._observation.known_state(position)

    def has_visited(self, position: Position) -> bool:
        return position in self._pruned or self._observation.has_visited(position)

    def is_pruned(self, position: Position) -> bool:
        return position in self._pruned

    @property
    def known_free_cells(self):
        return tuple(
            position for position in self._observation.known_free_cells
            if position not in self._pruned
        )


class _PrunedSetUnion:
    """Allocation-free membership view over existing and newly pruned cells."""

    __slots__ = ("_first", "_second")

    def __init__(self, first: set[Position], second: set[Position]):
        self._first = first
        self._second = second

    def __contains__(self, position: Position) -> bool:
        return position in self._first or position in self._second


class CutDFS(ShortestBacktrackingDFS):
    """Shortest-backtracking DFS with strict pruning and shortest evacuation."""

    name = "cut_dfs"
    VERSION = "1.3"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._pruned_cells: set[Position] = set()
        self._prune_events = 0
        self._prune_checks = 0
        self._prune_full_scans = 0
        self._last_scan_signature: tuple[int | None, int | None] | None = None
        self._last_flood_signature: int | None = None
        self._incremental_cache_ready = False
        self._visible_cells_cache: set[Position] = set()
        self._visible_by_row_cache: dict[int, list[int]] = {}
        self._known_free_cells_cache: set[Position] = set()
        self._known_free_unvisited_cache: set[Position] = set()
        self._route_free_mask = None
        self._route_mask_origin: tuple[int, int] | None = None
        self._route_mask_dirty = True
        self._route_bfs_queue = None
        self._route_bfs_parent = None
        self._route_bfs_seen = None
        self._route_bfs_path = None
        self._route_bfs_generation = 0
        # Relative movement order is invariant for a fixed (heading,
        # handedness) pair.  Cache the tiny Numba argument arrays instead of
        # allocating two NumPy arrays for every route replan.
        self._route_bfs_direction_cache: dict[Any, tuple[Any, Any]] = {}
        self._route_observed_map_version = -1
        self._path_replan_skips_obstacle_only = 0
        # Delta sets consumed by the next exact pruning scan.  The union of
        # visible cells and enclosed UNKNOWN cells is monotonic in a static
        # map, so only candidates adjacent to newly classified cells can
        # change their known-FREE fringe eligibility.
        self._newly_visible_since_scan: set[Position] = set()
        self._newly_free_unvisited_since_scan: set[Position] = set()
        # Monotonic row bitsets store cells ever proven enclosed. This avoids
        # rebuilding a large Python tuple-set of the same interior on every
        # later topology scan.
        self._enclosed_unknown_cache: set[Position] = set()
        self._enclosed_cache_mode: str | None = None
        self._enclosed_row_bits: dict[int, int] = {}
        self._enclosed_bit_min_x: int | None = None
        self._enclosed_cache_initialized = False
        self._topology_dirty = False
        self._last_enclosed_detection_was_full = False
        self._frontier_cells_cache: set[Position] = set()
        self._visible_bounds: tuple[int, int, int, int] | None = None
        self._last_pruned_region_size = 0
        self._total_pruned_region_cells = 0
        self._last_pruned_unknown_count = 0
        self._last_pruned_known_free_count = 0
        self._total_pruned_unknown_count = 0
        self._total_pruned_known_free_count = 0
        self._last_zero_liberty_component_count = 0
        self._evacuation_path: list[Position] | None = None
        self._evacuation_target: Position | None = None
        self._evacuation_events = 0
        self._evacuation_moves = 0
        self._evacuation_replans = 0
        self._evacuation_active = False
        self._physical_observation: AgentObservation | None = None

    @staticmethod
    def _neighbors(position: Position):
        x, y = position
        yield x, y - 1
        yield x + 1, y
        yield x, y + 1
        yield x - 1, y

    @classmethod
    def _visible_addition_may_split_unknown(
        cls, position: Position, visible: set[Position]
    ) -> bool:
        """Conservatively detect whether one new visible cell may split UNKNOWN.

        Removing a visible cell can only change exterior connectivity if its
        UNKNOWN four-neighbors become disconnected. A sufficient *safe-to-skip*
        condition is that all UNKNOWN cardinal neighbors are connected through
        the eight-cell ring around the new cell. Ring edges are ordinary
        four-neighbor edges (cardinal-to-diagonal). If that local detour exists,
        every path that previously used the removed cell can be rerouted around
        it. If the detour is absent, return True and perform the exact global
        connectivity scan; this may cause conservative extra scans but cannot
        miss an enclosure.

        New cells in one local observation are tested and inserted sequentially.
        Thus a later cell in the same batch is still treated as UNKNOWN while
        earlier cells are checked. This catches multi-cell separators that
        would be missed if the entire observation batch were inserted before
        testing each cell.
        """
        x, y = position
        ring = (
            (x, y - 1),       # N
            (x + 1, y - 1),   # NE
            (x + 1, y),       # E
            (x + 1, y + 1),   # SE
            (x, y + 1),       # S
            (x - 1, y + 1),   # SW
            (x - 1, y),       # W
            (x - 1, y - 1),   # NW
        )
        unknown_cardinals = [
            index for index in (0, 2, 4, 6)
            if ring[index] not in visible
        ]
        if len(unknown_cardinals) <= 1:
            return False

        available = [cell not in visible for cell in ring]
        start = unknown_cardinals[0]
        reached = {start}
        queue = [start]
        head = 0
        while head < len(queue):
            index = queue[head]
            head += 1
            for neighbor_index in ((index - 1) & 7, (index + 1) & 7):
                if available[neighbor_index] and neighbor_index not in reached:
                    reached.add(neighbor_index)
                    queue.append(neighbor_index)
        return any(index not in reached for index in unknown_cardinals[1:])

    def _is_enclosed_unknown(self, position: Position) -> bool:
        if self._enclosed_cache_mode != "bits":
            return position in self._enclosed_unknown_cache
        if self._enclosed_bit_min_x is None:
            return False
        x, y = position
        column = x - self._enclosed_bit_min_x
        if column < 0:
            return False
        return bool((self._enclosed_row_bits.get(y, 0) >> column) & 1)

    def _merge_enclosed_row_masks(
        self, row_masks: dict[int, int], min_x: int
    ) -> set[Position]:
        """Merge newly enclosed row bitmasks and return only newly added cells."""
        if self._enclosed_bit_min_x is None:
            self._enclosed_bit_min_x = min_x
        elif min_x < self._enclosed_bit_min_x:
            shift = self._enclosed_bit_min_x - min_x
            for y in tuple(self._enclosed_row_bits):
                self._enclosed_row_bits[y] <<= shift
            self._enclosed_bit_min_x = min_x
        elif min_x > self._enclosed_bit_min_x:
            # The observed bounding box is monotonic in the simulator, so this
            # branch is only for external observation doubles that reset/shrink.
            self._enclosed_row_bits.clear()
            self._enclosed_bit_min_x = min_x
            self._enclosed_cache_initialized = False

        newly_enclosed: set[Position] = set()
        for y, bits in row_masks.items():
            previous = self._enclosed_row_bits.get(y, 0)
            added = bits & ~previous
            self._enclosed_row_bits[y] = previous | bits
            while added:
                lowest = added & -added
                column = lowest.bit_length() - 1
                newly_enclosed.add((min_x + column, y))
                added ^= lowest
        return newly_enclosed

    @staticmethod
    def _enclosed_unknown_row_masks_by_bitrows(
        visible_by_row: dict[int, list[int]],
        min_x: int,
        min_y: int,
        width: int,
        height: int,
    ) -> dict[int, int]:
        """Pure-Python 4-connected exterior flood using packed row bitsets."""
        full = (1 << width) - 1
        unknown_rows: list[int] = []
        for row in range(height):
            visible_bits = 0
            for x in visible_by_row.get(min_y + row, ()):
                visible_bits |= 1 << (x - min_x)
            unknown_rows.append(full ^ visible_bits)

        exterior_rows = [0] * height
        queue: list[int] = []
        queued: set[int] = set()

        def add(row: int, bits: int) -> None:
            new_bits = bits & unknown_rows[row] & ~exterior_rows[row]
            if new_bits:
                exterior_rows[row] |= new_bits
                if row not in queued:
                    queued.add(row)
                    queue.append(row)

        # The padded frame is entirely UNKNOWN and connected to the exterior.
        add(0, unknown_rows[0])
        add(height - 1, unknown_rows[height - 1])
        left_bit = 1
        right_bit = 1 << (width - 1)
        for row in range(height):
            add(row, left_bit)
            add(row, right_bit)

        head = 0
        while head < len(queue):
            row = queue[head]
            head += 1
            queued.discard(row)
            reach = exterior_rows[row]

            # Close every horizontal UNKNOWN run containing a seed. Repeated
            # one-bit dilation cannot jump over a visible wall.
            while True:
                expanded = (
                    reach | (reach << 1) | (reach >> 1)
                ) & unknown_rows[row] & full
                if expanded == reach:
                    break
                reach = expanded
            if reach != exterior_rows[row]:
                exterior_rows[row] = reach
            if row > 0:
                add(row - 1, reach)
            if row + 1 < height:
                add(row + 1, reach)

        interior_bits = full ^ left_bit ^ right_bit
        result: dict[int, int] = {}
        for row in range(1, height - 1):
            enclosed = unknown_rows[row] & ~exterior_rows[row] & interior_bits
            if enclosed:
                result[min_y + row] = enclosed
        return result

    def _refresh_frontier_index(
        self, observation: AgentObservation, affected: set[Position]
    ) -> None:
        """Refresh only frontier cells whose own/neighbor state may have changed."""
        pruned = self._pruned_cells
        visible = self._visible_cells_cache
        free_cells = self._known_free_cells_cache
        frontier = self._frontier_cells_cache
        for position in affected:
            if position in pruned or position not in free_cells:
                frontier.discard(position)
                continue
            x, y = position
            is_frontier = False
            for neighbor in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
                # The visible index contains every known non-UNKNOWN cell
                # (FREE or OBSTACLE). Absence therefore has exactly the same
                # frontier meaning as known_state() returning None/UNKNOWN.
                if neighbor not in pruned and neighbor not in visible:
                    is_frontier = True
                    break
            if is_frontier:
                frontier.add(position)
            else:
                frontier.discard(position)

    def _shortest_path(
        self, known_free: set[Position], start: Position, goals: set[Position]
    ) -> list[Position] | None:
        if start not in known_free or not goals:
            return None
        queue: deque[Position] = deque([start])
        parent: dict[Position, Position | None] = {start: None}
        target = None
        while queue:
            current = queue.popleft()
            if current in goals:
                target = current
                break
            for neighbor in self._neighbors(current):
                if neighbor in parent or neighbor not in known_free:
                    continue
                parent[neighbor] = current
                queue.append(neighbor)
        if target is None:
            return None
        path = [target]
        while parent[path[-1]] is not None:
            path.append(parent[path[-1]])  # type: ignore[arg-type]
        path.reverse()
        return path

    def _ensure_route_bfs_buffers(self) -> None:
        if _np is None or self._route_free_mask is None:
            return
        size = int(self._route_free_mask.size)
        if self._route_bfs_queue is None or self._route_bfs_queue.size < size:
            self._route_bfs_queue = _np.empty(size, dtype=_np.int32)
            self._route_bfs_parent = _np.empty(size, dtype=_np.int32)
            self._route_bfs_seen = _np.zeros(size, dtype=_np.int32)
            self._route_bfs_path = _np.empty(size, dtype=_np.int32)
            self._route_bfs_generation = 0

    def _rebuild_route_free_mask(self) -> None:
        """Build a dense raster solely from the private known-FREE index."""
        if _np is None or not self._known_free_cells_cache:
            self._route_free_mask = None
            self._route_mask_origin = None
            self._route_mask_dirty = False
            return
        coords = _np.fromiter(
            self._known_free_cells_cache,
            dtype=_np.dtype([("x", _np.int32), ("y", _np.int32)]),
            count=len(self._known_free_cells_cache),
        )
        xs, ys = coords["x"], coords["y"]
        min_x, max_x = int(xs.min()), int(xs.max())
        min_y, max_y = int(ys.min()), int(ys.max())
        origin_x, origin_y = min_x - 16, min_y - 16
        width, height = max(64, max_x - min_x + 33), max(64, max_y - min_y + 33)
        mask = _np.zeros((height, width), dtype=_np.bool_)
        mask[ys - origin_y, xs - origin_x] = True
        self._route_free_mask = mask
        self._route_mask_origin = (origin_x, origin_y)
        self._route_mask_dirty = False
        self._ensure_route_bfs_buffers()

    def _update_route_free_mask(self, position: Position) -> None:
        """Add a newly observed FREE cell; grow the private raster geometrically."""
        if _np is None:
            return
        if self._route_mask_dirty or self._route_free_mask is None or self._route_mask_origin is None:
            self._rebuild_route_free_mask()
            return
        mask = self._route_free_mask
        ox, oy = self._route_mask_origin
        height, width = mask.shape
        x, y = position
        if ox <= x < ox + width and oy <= y < oy + height:
            mask[y - oy, x - ox] = True
            return
        new_ox, new_oy, new_w, new_h = ox, oy, width, height
        while x < new_ox:
            new_ox -= new_w
            new_w *= 2
        while x >= new_ox + new_w:
            new_w *= 2
        while y < new_oy:
            new_oy -= new_h
            new_h *= 2
        while y >= new_oy + new_h:
            new_h *= 2
        expanded = _np.zeros((new_h, new_w), dtype=_np.bool_)
        row_offset, col_offset = oy - new_oy, ox - new_ox
        expanded[row_offset:row_offset + height, col_offset:col_offset + width] = mask
        expanded[y - new_oy, x - new_ox] = True
        self._route_free_mask = expanded
        self._route_mask_origin = (new_ox, new_oy)
        self._ensure_route_bfs_buffers()

    def _known_free_path(self, start: Position, goal: Position, heading) -> list[Position] | None:
        """Compiled equivalent of known_free_shortest_path with identical ties."""
        if not self._incremental_cache_ready or _njit is None or _np is None:
            return known_free_shortest_path(
                self._known_free_cells_cache, start, goal, heading, self.handedness
            )
        if self._route_mask_dirty or self._route_free_mask is None:
            self._rebuild_route_free_mask()
        if self._route_free_mask is None or self._route_mask_origin is None:
            return known_free_shortest_path(
                self._known_free_cells_cache, start, goal, heading, self.handedness
            )
        self._ensure_route_bfs_buffers()
        if self._route_bfs_generation >= 2_000_000_000:
            self._route_bfs_seen.fill(0)
            self._route_bfs_generation = 1
        else:
            self._route_bfs_generation += 1
        cached_directions = self._route_bfs_direction_cache.get(heading)
        if cached_directions is None:
            from algorithms.directional_search import relative_action_order
            order = relative_action_order(heading, self.handedness)
            cached_directions = (
                _np.asarray([ACTION_DELTAS[action][0] for action in order], dtype=_np.int32),
                _np.asarray([ACTION_DELTAS[action][1] for action in order], dtype=_np.int32),
            )
            self._route_bfs_direction_cache[heading] = cached_directions
        dxs, dys = cached_directions
        mask = self._route_free_mask
        width, height = int(mask.shape[1]), int(mask.shape[0])
        ox, oy = self._route_mask_origin
        length = _known_free_bfs_path_numba(
            mask.reshape(-1), width, height, ox, oy,
            start[0], start[1], goal[0], goal[1], dxs, dys,
            self._route_bfs_queue, self._route_bfs_parent,
            self._route_bfs_seen, self._route_bfs_path, self._route_bfs_generation,
        )
        if length <= 0:
            return None
        result: list[Position] = []
        for index in range(length - 1, -1, -1):
            flat = int(self._route_bfs_path[index])
            y, x = divmod(flat, width)
            result.append((x + ox, y + oy))
        return result

    def _refresh_incremental_caches(self, observation: AgentObservation) -> bool:
        """Maintain visible/free/unvisited sets from each five-cell observation.

        The private map and visited set are monotonic during a static-map run.
        Once initialized, a decision adds at most five observations and can
        remove only the current cell from the FREE-unvisited fringe. This avoids
        rebuilding those O(known-map-size) sets for every pruning scan.
        """
        if not self._incremental_cache_ready:
            iter_known_items = getattr(observation, "_iter_known_items", None)
            if callable(iter_known_items):
                known_items = iter_known_items()
            else:
                known_cells = getattr(observation, "known_cells", None)
                if known_cells is None:
                    return False
                known_items = (
                    (cell.position, cell.state) for cell in known_cells
                )

            has_visited = getattr(observation, "has_visited", None)
            if callable(has_visited):
                is_visited = has_visited
            else:
                visited = set(getattr(observation, "visited_cells", ()))
                is_visited = visited.__contains__

            min_x = min_y = None
            max_x = max_y = None
            affected_frontiers: set[Position] = set()
            for position, state in known_items:
                x, y = position
                if state is not CellState.UNKNOWN:
                    if position not in self._visible_cells_cache:
                        self._visible_cells_cache.add(position)
                        self._visible_by_row_cache.setdefault(y, []).append(x)
                        self._newly_visible_since_scan.add(position)
                    affected_frontiers.add(position)
                    affected_frontiers.update(self._neighbors(position))
                    min_x = x if min_x is None else min(min_x, x)
                    max_x = x if max_x is None else max(max_x, x)
                    min_y = y if min_y is None else min(min_y, y)
                    max_y = y if max_y is None else max(max_y, y)
                if state is CellState.FREE:
                    self._known_free_cells_cache.add(position)
                    if not is_visited(position) and position not in self._pruned_cells:
                        self._known_free_unvisited_cache.add(position)
                        self._newly_free_unvisited_since_scan.add(position)
            self._route_mask_dirty = True
            self._rebuild_route_free_mask()
            for xs in self._visible_by_row_cache.values():
                xs.sort()
            if min_x is not None:
                self._visible_bounds = (min_x, max_x, min_y, max_y)
            self._incremental_cache_ready = True
            # The initial private footprint may already contain one or more
            # loops; establish the exact enclosed-UNKNOWN cache once.
            self._topology_dirty = True
            self._refresh_frontier_index(observation, affected_frontiers)
        else:
            latest = getattr(observation, "latest_observation", None)
            cells = getattr(latest, "cells", None)
            if cells is None:
                # External observation doubles may not expose incremental
                # observations. Rebuild from their full public snapshot.
                known_cells = getattr(observation, "known_cells", None)
                if known_cells is None:
                    return False
                self._visible_cells_cache.clear()
                self._visible_by_row_cache.clear()
                self._known_free_cells_cache.clear()
                self._known_free_unvisited_cache.clear()
                self._newly_visible_since_scan.clear()
                self._newly_free_unvisited_since_scan.clear()
                self._enclosed_unknown_cache.clear()
                self._enclosed_cache_mode = None
                self._enclosed_row_bits.clear()
                self._enclosed_bit_min_x = None
                self._enclosed_cache_initialized = False
                self._topology_dirty = True
                self._frontier_cells_cache.clear()
                self._visible_bounds = None
                self._incremental_cache_ready = False
                return self._refresh_incremental_caches(observation)

            has_visited = getattr(observation, "has_visited", None)
            affected_frontiers: set[Position] = set()
            for cell in cells:
                position = cell.position
                x, y = position
                state = cell.state
                if state is not CellState.UNKNOWN and position not in self._visible_cells_cache:
                    # Evaluate this deletion before adding it to the visible
                    # set. Processing a batch sequentially is important: later
                    # cells in the same cross remain UNKNOWN while earlier
                    # cells are checked for possible articulation behavior.
                    if (
                        not self._topology_dirty
                        and self._visible_addition_may_split_unknown(
                            position, self._visible_cells_cache
                        )
                    ):
                        self._topology_dirty = True
                    self._visible_cells_cache.add(position)
                    insort(self._visible_by_row_cache.setdefault(y, []), x)
                    self._newly_visible_since_scan.add(position)
                    affected_frontiers.add(position)
                    affected_frontiers.update(self._neighbors(position))
                    if self._visible_bounds is None:
                        self._visible_bounds = (x, x, y, y)
                    else:
                        min_x, max_x, min_y, max_y = self._visible_bounds
                        self._visible_bounds = (
                            min(min_x, x), max(max_x, x),
                            min(min_y, y), max(max_y, y),
                        )
                if state is CellState.FREE:
                    was_free = position in self._known_free_cells_cache
                    self._known_free_cells_cache.add(position)
                    if not was_free:
                        self._update_route_free_mask(position)
                    visited = (
                        bool(has_visited(position)) if callable(has_visited)
                        else position in getattr(observation, "visited_cells", ())
                    )
                    if visited or position in self._pruned_cells:
                        self._known_free_unvisited_cache.discard(position)
                    else:
                        self._known_free_unvisited_cache.add(position)
                        if not was_free:
                            self._newly_free_unvisited_since_scan.add(position)
                else:
                    if position in self._known_free_cells_cache:
                        self._route_mask_dirty = True
                    self._known_free_cells_cache.discard(position)
                    self._known_free_unvisited_cache.discard(position)
            if affected_frontiers:
                self._refresh_frontier_index(observation, affected_frontiers)

        # The agent's current cell is necessarily visited, including after a
        # successful move into a previously known FREE target.
        self._known_free_unvisited_cache.discard(observation.position)
        self._newly_free_unvisited_since_scan.discard(observation.position)
        return True

    def _prepare_evacuation(
        self, observation: AgentObservation, newly_pruned: set[Position]
    ) -> None:
        """Reserve a shortest route to the previous pending DFS branch point.

        This is part of the pruning transition only. The existing DFS/BFS
        implementations and their normal target policies remain unchanged.
        Routes are planned on the original known-FREE map, so known-FREE
        pruned cells may be used as transit shortcuts.
        """
        known_free = (
            self._known_free_cells_cache
            if self._incremental_cache_ready
            else set(observation.known_free_cells)
        )
        all_pruned = _PrunedSetUnion(self._pruned_cells, newly_pruned)
        exploration_view = _PrunedObservationView(observation, all_pruned)
        current = observation.position
        self._clear_route()
        self._evacuation_path = None
        self._evacuation_target = None
        self._evacuation_active = False

        # If the current cell itself is an unpruned DFS branch point, it is
        # already a valid return point. Do not walk away to another boundary
        # cell merely because it has a continuation outside the pruned pocket.
        if self._has_pending_known_branch(exploration_view, current):
            # No route is needed: the agent is already at a valid unpruned
            # branch point and can resume the original DFS from here.
            return

        # The previous pending ancestor is the last eligible node on the
        # current DFS stack. Keep the original stack ordering; BFS only chooses
        # the shortest route to that fixed destination.
        target = None
        for node in reversed(self._stack[:-1]):
            if node in all_pruned:
                continue
            if self._has_pending_known_branch(exploration_view, node):
                target = node
                break

        if target is not None:
            path = self._shortest_path(known_free, current, {target})
            if path and len(path) > 1:
                self._evacuation_path = path
                self._evacuation_target = target
                self._evacuation_active = True
                self._route_target = target
                self._route_kind = "stack"
                self._route_path = path
                self._route_map_version = self._route_free_version(observation)
                self._route_observed_map_version = int(
                    getattr(observation, "known_map_version", 0)
                )
                self._evacuation_events += 1
                return

        # Preserve the original nearest unpruned-boundary exit as a fallback
        # when no pending DFS ancestor is currently known.
        # Every unpruned exit adjacent to the newly captured component must be
        # one of its four-neighbors. Generate that boundary locally instead of
        # materializing and scanning the entire known-FREE map.
        boundary_cells: set[Position] = set()
        for pruned_position in newly_pruned:
            for cell in self._neighbors(pruned_position):
                if cell in known_free and cell not in all_pruned:
                    boundary_cells.add(cell)
        if not boundary_cells:
            return
        exits = {
            cell for cell in boundary_cells
            if any(
                neighbor in known_free
                and neighbor not in all_pruned
                and neighbor not in boundary_cells
                for neighbor in self._neighbors(cell)
            )
        } or boundary_cells
        path = self._shortest_path(known_free, current, exits)
        if path and len(path) > 1:
            self._evacuation_path = path
            self._evacuation_target = path[-1]
            self._evacuation_active = True
            self._route_target = path[-1]
            self._route_kind = "branch"
            self._route_path = path
            self._route_map_version = self._route_free_version(observation)
            self._route_observed_map_version = int(
                getattr(observation, "known_map_version", 0)
            )
            self._evacuation_events += 1

    @staticmethod
    def _enclosed_unknown_by_intervals(
        visible_by_row: dict[int, list[int]],
        min_x: int,
        min_y: int,
        width: int,
        height: int,
    ) -> set[Position]:
        """Find holes in the visible footprint using row-run connectivity.

        For sparse, wide explored footprints, flooding every UNKNOWN cell in
        the bounding rectangle is wasteful. This exact 4-connected complement
        representation stores maximal horizontal UNKNOWN intervals instead.
        Intervals in adjacent rows are connected iff their x-ranges overlap.
        The padded border is the exterior component; every other interval is
        an enclosed UNKNOWN region.
        """
        rows: list[list[tuple[int, int, int]]] = []
        parent: list[int] = []
        sizes: list[int] = []

        def add_interval(start: int, end: int, row_index: int) -> None:
            node = len(parent)
            parent.append(node)
            sizes.append(end - start + 1)
            rows[row_index].append((start, end, node))

        def find(node: int) -> int:
            while parent[node] != node:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        def union(first: int, second: int) -> None:
            root_a = find(first)
            root_b = find(second)
            if root_a == root_b:
                return
            if sizes[root_a] < sizes[root_b]:
                root_a, root_b = root_b, root_a
            parent[root_b] = root_a
            sizes[root_a] += sizes[root_b]

        for row_index in range(height):
            rows.append([])
            absolute_y = min_y + row_index
            xs = (
                x - min_x for x in visible_by_row.get(absolute_y, ())
            )
            cursor = 0
            for x_index in xs:
                if cursor < x_index:
                    add_interval(cursor, x_index - 1, row_index)
                cursor = x_index + 1
            if cursor < width:
                add_interval(cursor, width - 1, row_index)

        outside = len(parent)
        parent.append(outside)
        sizes.append(width * height)

        # All UNKNOWN runs touching the padded frame belong to the exterior.
        for row_index, intervals in enumerate(rows):
            for start, end, node in intervals:
                if (
                    row_index == 0
                    or row_index == height - 1
                    or start == 0
                    or end == width - 1
                ):
                    union(node, outside)

        # Join vertically adjacent UNKNOWN cells. Since each row is partitioned
        # into disjoint intervals, a two-pointer sweep finds all overlaps.
        for row_index in range(height - 1):
            upper = rows[row_index]
            lower = rows[row_index + 1]
            i = j = 0
            while i < len(upper) and j < len(lower):
                upper_start, upper_end, upper_node = upper[i]
                lower_start, lower_end, lower_node = lower[j]
                if upper_start <= lower_end and lower_start <= upper_end:
                    union(upper_node, lower_node)
                if upper_end < lower_end:
                    i += 1
                elif lower_end < upper_end:
                    j += 1
                else:
                    i += 1
                    j += 1

        outside_root = find(outside)
        enclosed: set[Position] = set()
        for row_index in range(1, height - 1):
            absolute_y = min_y + row_index
            for start, end, node in rows[row_index]:
                if find(node) == outside_root:
                    continue
                for x_index in range(max(1, start), min(width - 2, end) + 1):
                    enclosed.add((min_x + x_index, absolute_y))
        return enclosed

    def _enclosed_components(
        self, observation: AgentObservation
    ) -> list[set[Position]]:
        """Return Go-style captured regions using one exterior flood fill.

        The cumulative observed footprint is the enclosing boundary for this
        topological test. Every genuinely observed cell (FREE or OBSTACLE) blocks the exterior flood; an algorithmic PRUNED label never
        creates a boundary by itself.

        1. Flood from a one-cell padded box around the observed footprint
           through every non-visible cell. These cells are the outside-connected
           unknown space (the remaining liberties).
        2. Non-visible cells inside the box that the flood cannot reach are
           zero-liberty UNKNOWN territory and are captured.
        3. Add known-FREE, unvisited cells whose four neighbors are all either
           genuinely visible or inside the captured UNKNOWN territory. These
           are the known-FREE interior fringe: they cannot expose an outside
           unknown cell and therefore have no remaining exploration value.
        4. Return connected components of the union. This single captured mask
           replaces separate trajectory-loop and route-plus-obstacle tests.

        Four-neighbor connectivity is used throughout, matching the simulator's
        legal movement graph. Missing cells and UNKNOWN cells connected to the
        padded exterior remain liberties and prevent capture.
        """
        self._last_enclosed_detection_was_full = False
        if self._incremental_cache_ready:
            visible = self._visible_cells_cache
            visible_by_row = self._visible_by_row_cache
            known_free_unvisited = self._known_free_unvisited_cache
            if not visible or self._visible_bounds is None:
                return []
            min_x, max_x, min_y, max_y = self._visible_bounds
        else:
            # Direct calls with lightweight observations (e.g. unit tests) do
            # not necessarily pass through _update_pruning. Retain the complete
            # snapshot fallback for those callers.
            iter_known_items = getattr(observation, "_iter_known_items", None)
            if callable(iter_known_items):
                known_items = iter_known_items()
            else:
                known_items = (
                    (cell.position, cell.state) for cell in observation.known_cells
                )
            has_visited = getattr(observation, "has_visited", None)
            if callable(has_visited):
                is_visited = has_visited
            else:
                visited = set(observation.visited_cells)
                is_visited = visited.__contains__

            visible = set()
            visible_by_row: dict[int, list[int]] = {}
            known_free_unvisited = set()
            min_x = min_y = None
            max_x = max_y = None
            for position, state in known_items:
                x, y = position
                if state is not CellState.UNKNOWN:
                    visible.add(position)
                    visible_by_row.setdefault(y, []).append(x)
                    min_x = x if min_x is None else min(min_x, x)
                    max_x = x if max_x is None else max(max_x, x)
                    min_y = y if min_y is None else min(min_y, y)
                    max_y = y if max_y is None else max(max_y, y)
                if (
                    state is CellState.FREE
                    and position not in self._pruned_cells
                    and not is_visited(position)
                ):
                    known_free_unvisited.add(position)
            if not visible:
                return []
            for xs in visible_by_row.values():
                xs.sort()

        min_x -= 1
        max_x += 1
        min_y -= 1
        max_y += 1

        enclosed_unknown: set[Position] | None = None
        if (
            self._incremental_cache_ready
            and self._enclosed_cache_initialized
            and not self._topology_dirty
        ):
            # No new cycle was added to the connected visible footprint, so
            # the exterior-connected UNKNOWN component cannot have split.
            # Reuse the exact monotonic cache and process only local deltas.
            newly_enclosed: set[Position] = set()
            is_enclosed = self._is_enclosed_unknown
            self._last_enclosed_detection_was_full = False
        else:
            width = max_x - min_x + 1
            height = max_y - min_y + 1
            size = width * height
            row_masks: dict[int, int] | None = None
            use_row_bits = size >= 16384 or self._enclosed_cache_mode == "bits"

            if size >= 1024 and _scipy_label is not None and _np is not None:
                # Use compiled 4-connected labeling once the Python per-cell
                # queue becomes more expensive than building a compact mask.
                unknown_mask = _np.ones((height, width), dtype=_np.uint8)
                for y, xs in visible_by_row.items():
                    row = y - min_y
                    if 0 <= row < height:
                        for x in xs:
                            column = x - min_x
                            if 0 <= column < width:
                                unknown_mask[row, column] = 0
                labels, _ = _scipy_label(
                    unknown_mask, structure=_FOUR_CONNECTED_STRUCTURE
                )
                outside_label = int(labels[0, 0])
                if use_row_bits:
                    row_masks = {}
                    for row in range(1, height - 1):
                        enclosed_row = (labels[row] != 0) & (labels[row] != outside_label)
                        packed = _np.packbits(enclosed_row, bitorder="little")
                        bits = int.from_bytes(packed.tobytes(), "little")
                        if bits:
                            row_masks[min_y + row] = bits
                else:
                    rows, columns = _np.nonzero(
                        (labels != 0) & (labels != outside_label)
                    )
                    enclosed_unknown = {
                        (min_x + int(column), min_y + int(row))
                        for row, column in zip(rows, columns)
                    }
            elif size >= 1024:
                # Packed-row fallback avoids per-cell Python queue objects when
                # the optional SciPy accelerator is not installed.
                row_masks = self._enclosed_unknown_row_masks_by_bitrows(
                    visible_by_row, min_x, min_y, width, height
                )
                if not use_row_bits:
                    enclosed_unknown = set()
                    for y, bits in row_masks.items():
                        while bits:
                            lowest = bits & -bits
                            column = lowest.bit_length() - 1
                            enclosed_unknown.add((min_x + column, y))
                            bits ^= lowest
                    row_masks = None
            elif len(visible) * 2 < size:
                enclosed_unknown = self._enclosed_unknown_by_intervals(
                    visible_by_row, min_x, min_y, width, height
                )
            else:
                # 0=unseen UNKNOWN, 1=observed, 2=outside-connected UNKNOWN.
                mask = bytearray(size)
                for x, y in visible:
                    mask[(y - min_y) * width + x - min_x] = 1
                queue = deque()
                for x in range(width):
                    queue.append(x)
                    queue.append(size - width + x)
                for y in range(1, height - 1):
                    queue.append(y * width)
                    queue.append(y * width + width - 1)
                for index in queue:
                    mask[index] = 2
                while queue:
                    index = queue.popleft()
                    row, column = divmod(index, width)
                    if row > 0:
                        neighbor = index - width
                        if mask[neighbor] == 0:
                            mask[neighbor] = 2
                            queue.append(neighbor)
                    if column + 1 < width:
                        neighbor = index + 1
                        if mask[neighbor] == 0:
                            mask[neighbor] = 2
                            queue.append(neighbor)
                    if row + 1 < height:
                        neighbor = index + width
                        if mask[neighbor] == 0:
                            mask[neighbor] = 2
                            queue.append(neighbor)
                    if column > 0:
                        neighbor = index - 1
                        if mask[neighbor] == 0:
                            mask[neighbor] = 2
                            queue.append(neighbor)

                enclosed_unknown = {
                    (x, y)
                    for x in range(min_x + 1, max_x)
                    for y in range(min_y + 1, max_y)
                    if mask[(y - min_y) * width + x - min_x] == 0
                }

            if self._incremental_cache_ready:
                if use_row_bits:
                    if self._enclosed_cache_mode != "bits":
                        # Migrate the small-map set once when the bounding box
                        # crosses the large-map threshold. Thereafter only new
                        # enclosed cells are materialized as coordinate tuples.
                        previous_masks: dict[int, int] = {}
                        for x, y in self._enclosed_unknown_cache:
                            previous_masks[y] = previous_masks.get(y, 0) | (1 << (x - min_x))
                        if previous_masks:
                            self._merge_enclosed_row_masks(previous_masks, min_x)
                        elif self._enclosed_bit_min_x is None:
                            self._enclosed_bit_min_x = min_x
                        self._enclosed_unknown_cache.clear()
                        self._enclosed_cache_mode = "bits"
                    if row_masks is None:
                        row_masks = {}
                        for x, y in enclosed_unknown or ():
                            row_masks[y] = row_masks.get(y, 0) | (1 << (x - min_x))
                    newly_enclosed = self._merge_enclosed_row_masks(row_masks, min_x)
                else:
                    assert enclosed_unknown is not None
                    newly_enclosed = enclosed_unknown.difference(
                        self._enclosed_unknown_cache
                    )
                    self._enclosed_unknown_cache.update(enclosed_unknown)
                    self._enclosed_cache_mode = "set"
                self._enclosed_cache_initialized = True
                self._topology_dirty = False
                is_enclosed = self._is_enclosed_unknown
            else:
                if row_masks is not None:
                    enclosed_unknown = set()
                    for y, bits in row_masks.items():
                        while bits:
                            lowest = bits & -bits
                            column = lowest.bit_length() - 1
                            enclosed_unknown.add((min_x + column, y))
                            bits ^= lowest
                newly_enclosed = set()
                is_enclosed = (enclosed_unknown or set()).__contains__
            self._last_enclosed_detection_was_full = True

        # Merge the known-FREE interior fringe into the same captured mask.
        # A FREE cell is safe to prune only if it has no adjacent unknown
        # position connected to the exterior (or outside the observed box).
        captured_free: set[Position] = set()
        if self._incremental_cache_ready:
            # A FREE candidate can change from non-captured to captured only
            # when it is newly discovered or one of its four neighbors becomes
            # classified as visible/enclosed.  In a static map, visibility only
            # grows and the exterior-connected UNKNOWN component only shrinks.
            # Thus this local delta is equivalent to rescanning every known
            # FREE-unvisited cell on every map-version change.
            newly_classified = set(self._newly_visible_since_scan)
            newly_classified.update(newly_enclosed)
            candidates_to_check = set(self._newly_free_unvisited_since_scan)
            for x, y in newly_classified:
                for neighbor in self._neighbors((x, y)):
                    if neighbor in known_free_unvisited:
                        candidates_to_check.add(neighbor)

            for x, y in candidates_to_check:
                if (
                    ((x, y - 1) in visible or is_enclosed((x, y - 1)))
                    and ((x + 1, y) in visible or is_enclosed((x + 1, y)))
                    and ((x, y + 1) in visible or is_enclosed((x, y + 1)))
                    and ((x - 1, y) in visible or is_enclosed((x - 1, y)))
                ):
                    captured_free.add((x, y))

            self._newly_visible_since_scan.clear()
            self._newly_free_unvisited_since_scan.clear()
        else:
            # Compatibility path for standalone calls with observation
            # doubles that do not support the simulator's incremental model.
            for x, y in known_free_unvisited:
                if (
                    ((x, y - 1) in visible or is_enclosed((x, y - 1)))
                    and ((x + 1, y) in visible or is_enclosed((x + 1, y)))
                    and ((x, y + 1) in visible or is_enclosed((x, y + 1)))
                    and ((x - 1, y) in visible or is_enclosed((x - 1, y)))
                ):
                    captured_free.add((x, y))

        if self._incremental_cache_ready:
            # All previously captured cells have already been committed to
            # _pruned_cells. Only newly enclosed UNKNOWN cells and newly
            # eligible FREE fringe cells can produce a new pruning event.
            captured = (newly_enclosed | captured_free) - self._pruned_cells
        else:
            captured = (enclosed_unknown | captured_free) - self._pruned_cells
        if not captured:
            return []

        # One component extraction over the unified captured mask. Sorting
        # seeds makes diagnostics and tests deterministic without changing
        # which cells are captured.
        components: list[set[Position]] = []
        unseen = set(captured)
        # Sorting once has the same component seed order as repeatedly taking
        # min(unseen), but avoids a fresh O(k) minimum scan for every component.
        for start in sorted(captured):
            if start not in unseen:
                continue
            unseen.remove(start)
            component = {start}
            component_queue: deque[Position] = deque([start])
            while component_queue:
                current = component_queue.popleft()
                for neighbor in self._neighbors(current):
                    if neighbor in unseen:
                        unseen.remove(neighbor)
                        component.add(neighbor)
                        component_queue.append(neighbor)
            components.append(component)

        return components


    def _before_pruning(self, observation, newly_pruned):
        self._prepare_evacuation(observation, newly_pruned)

    def _update_pruning(self, observation: AgentObservation) -> bool:
        cache_refreshed = self._refresh_incremental_caches(observation)
        if not cache_refreshed:
            self._incremental_cache_ready = False
            self._visible_cells_cache.clear()
            self._visible_by_row_cache.clear()
            self._known_free_cells_cache.clear()
            self._known_free_unvisited_cache.clear()
            self._newly_visible_since_scan.clear()
            self._newly_free_unvisited_since_scan.clear()
            self._enclosed_unknown_cache.clear()
            self._enclosed_cache_mode = None
            self._enclosed_row_bits.clear()
            self._enclosed_bit_min_x = None
            self._enclosed_cache_initialized = False
            self._topology_dirty = True
            self._frontier_cells_cache.clear()
            self._visible_bounds = None
        # Keep the historical logical-check counter, but run the expensive
        # flood fill only when the monotonic known-map footprint changes. A
        # visited-only change can only remove a FREE cell from the unvisited
        # fringe; it cannot create a newly capturable cell. Any fringe cell
        # captured by the previous scan was already committed to _pruned_cells.
        # Static terrain also means existing known cells never change state.
        map_version = getattr(observation, "known_map_version", None)
        count = getattr(observation, "visited_cell_count", None)
        if count is None:
            try:
                count = len(observation.visited_cells)
            except AttributeError:
                count = None
        count = int(count) if count is not None else None
        map_version = int(map_version) if map_version is not None else None
        signature = (count, map_version)
        if map_version is None:
            # Legacy observation doubles do not expose a map version, so keep
            # the original signature-based scan behavior for them.
            if signature == self._last_scan_signature:
                return False
            self._last_scan_signature = signature
            self._prune_checks += 1
        else:
            if signature != self._last_scan_signature:
                self._prune_checks += 1
                self._last_scan_signature = signature
            flood_signature = map_version
            if (
                flood_signature == self._last_flood_signature
                and (
                    not self._incremental_cache_ready
                    or (
                        not self._topology_dirty
                        and self._enclosed_cache_initialized
                    )
                )
            ):
                return False
            self._last_flood_signature = flood_signature

        if not self._incremental_cache_ready or self._topology_dirty or not self._enclosed_cache_initialized:
            self._prune_full_scans += 1
        components = self._enclosed_components(observation)
        if self._last_enclosed_detection_was_full:
            self._last_zero_liberty_component_count = len(components)
        newly_pruned: set[Position] = set()
        for component in components:
            newly_pruned.update(component)
        newly_pruned.difference_update(self._pruned_cells)
        if not newly_pruned:
            return False

        # One classification pass, without rebuilding the entire known map.
        unknown_count = 0
        known_free_count = 0
        if self._incremental_cache_ready:
            known_free = self._known_free_cells_cache
            visible = self._visible_cells_cache
            for position in newly_pruned:
                if position in known_free:
                    known_free_count += 1
                elif position not in visible:
                    unknown_count += 1
        else:
            for position in newly_pruned:
                state = observation.known_state(position)
                if state is None or state is CellState.UNKNOWN:
                    unknown_count += 1
                elif state is CellState.FREE:
                    known_free_count += 1

        self._before_pruning(observation, newly_pruned)
        self._pruned_cells.update(newly_pruned)
        self._known_free_unvisited_cache.difference_update(newly_pruned)
        self._newly_free_unvisited_since_scan.difference_update(newly_pruned)
        affected_frontiers = set(newly_pruned)
        for position in newly_pruned:
            affected_frontiers.update(self._neighbors(position))
        self._refresh_frontier_index(observation, affected_frontiers)
        self._prune_events += 1
        self._last_pruned_region_size = len(newly_pruned)
        self._total_pruned_region_cells += len(newly_pruned)
        self._last_pruned_unknown_count = unknown_count
        self._last_pruned_known_free_count = known_free_count
        self._total_pruned_unknown_count += unknown_count
        self._total_pruned_known_free_count += known_free_count

        # Pruning removes exploration targets, not DFS history. Invalidate a
        # stale in-flight route/pending move, but keep the original stack and
        # parent map so the reserved evacuation can return to its branch point.
        self._pending = None
        return True

    def _advance_route(self, observation: AgentObservation) -> Action | None:
        """Navigate on the physical known-FREE graph, but validate targets
        against the exploration view. Thus PRUNED cells may be transit cells,
        never destinations.
        """
        raw = getattr(self, "_physical_observation", None) or observation
        target = self._route_target
        if target is None:
            return None
        if target in self._pruned_cells:
            self._clear_route()
            return None
        if self._route_kind == "frontier":
            view = _PrunedObservationView(raw, self._pruned_cells)
            is_frontier = (
                target in self._frontier_cells_cache
                if self._incremental_cache_ready
                else is_known_frontier(view, target)
            )
            if not is_frontier:
                self._clear_route()
                return None

        current = raw.position
        if current == target:
            self._finish_route()
            return None

        path = self._route_path
        if path and len(path) > 1 and path[1] == current:
            path = path[1:]
        elif not path or path[0] != current:
            path = None

        route_version = self._route_free_version(raw)
        observed_map_version = int(getattr(raw, "known_map_version", 0))
        if (
            path is not None
            and self._route_map_version == route_version
            and observed_map_version != self._route_observed_map_version
        ):
            # The private knowledge map grew, but its known-FREE graph did
            # not. Newly observed obstacles cannot create a shorter route or
            # invalidate an already known-FREE path.
            self._path_replan_skips_obstacle_only += 1
        self._route_observed_map_version = observed_map_version
        if path is None or self._route_map_version != route_version:
            if self._incremental_cache_ready:
                known_free = self._known_free_cells_cache
            else:
                raw_known_free = getattr(raw, "known_free_cells", None)
                known_free = set(raw_known_free) if raw_known_free is not None else None
            path = (
                self._known_free_path(current, target, self._heading)
                if self._incremental_cache_ready and known_free is not None
                else known_free_shortest_path(
                    known_free, current, target, self._heading, self.handedness
                ) if known_free is not None else None
            )
            self._route_map_version = route_version
            self._path_replans += 1

        if path is None or len(path) < 2:
            self._clear_route()
            return None

        self._route_path = path
        action = action_between(current, path[1])
        self._heading = action
        if self._route_kind == "stack":
            self._stack_backtrack_moves += 1
        else:
            self._frontier_relocation_moves += 1
        return action

    @staticmethod
    def _route_free_version(observation: AgentObservation) -> int:
        """Return the version for the traversable map used by BFS.

        Legacy observation adapters do not expose known_free_version.  For
        those adapters, retain the old known_map_version behavior exactly.
        """
        value = getattr(observation, "known_free_version", None)
        if value is None:
            value = getattr(observation, "known_map_version", 0)
        return int(value)

    def _start_route(
        self,
        target: Position,
        kind: str,
        path: list[Position],
        observation: AgentObservation | None = None,
    ) -> None:
        """Start a route using the version of the graph BFS actually uses."""
        super()._start_route(target, kind, path, observation)
        if observation is not None:
            self._route_map_version = self._route_free_version(observation)
            self._route_observed_map_version = int(
                getattr(observation, "known_map_version", 0)
            )

    def _select_backtrack_action(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        """Keep the parent DFS target policy, while allowing BFS transit
        through known-FREE PRUNED cells. Only target eligibility is filtered.
        """
        raw = getattr(self, "_physical_observation", None) or observation
        if self._incremental_cache_ready:
            known_free = self._known_free_cells_cache
        else:
            raw_known_free = getattr(raw, "known_free_cells", None)
            known_free = set(raw_known_free) if raw_known_free is not None else None
        is_known_free = (
            known_free.__contains__
            if known_free is not None
            else lambda position: raw.known_state(position) is CellState.FREE
        )
        if not is_known_free(current):
            return None

        # Pending DFS ancestors always outrank global frontiers, even if a
        # frontier is closer. Pre-index only eligible ancestors, then search
        # by BFS layers. The first layer containing an eligible ancestor is
        # globally nearest; ties retain the original deepest-stack preference.
        stack_index: dict[Position, int] = {}
        for index, node in enumerate(self._stack[:-1]):
            if node in self._pruned_cells:
                continue
            if self._incremental_cache_ready:
                x, y = node
                has_branch = any(
                    neighbor in self._known_free_unvisited_cache
                    and neighbor not in self._discovered
                    for neighbor in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y))
                )
            else:
                has_branch = self._has_pending_known_branch(observation, node)
            if has_branch:
                stack_index[node] = index

        deltas = tuple(
            ACTION_DELTAS[action]
            for action in relative_action_order(self._heading, self.handedness)
        )
        queue: deque[Position] = deque([current])
        parent: dict[Position, Position | None] = {current: None}
        first_frontier: Position | None = None
        while queue:
            layer_size = len(queue)
            best_stack_target: Position | None = None
            best_stack_index = -1
            for _ in range(layer_size):
                node = queue.popleft()
                index = stack_index.get(node)
                if index is not None and index > best_stack_index:
                    best_stack_target = node
                    best_stack_index = index

                if node != current and first_frontier is None:
                    is_frontier = (
                        node in self._frontier_cells_cache
                        if self._incremental_cache_ready
                        else is_known_frontier(observation, node)
                    )
                    if is_frontier and node not in self._pruned_cells:
                        first_frontier = node

                x, y = node
                for dx, dy in deltas:
                    neighbor = (x + dx, y + dy)
                    if neighbor in parent or not is_known_free(neighbor):
                        continue
                    parent[neighbor] = node
                    queue.append(neighbor)

            if best_stack_target is not None:
                target = best_stack_target
                path = reconstruct_known_map_path(parent, target)
                stack_distance = len(self._stack) - 1 - best_stack_index
                if path is not None and len(path) > 1:
                    self._estimated_saved_moves += max(
                        0, stack_distance - (len(path) - 1)
                    )
                    self._start_route(target, "stack", path, raw)
                    return self._advance_route(raw)

            # If no pending ancestor exists at all, the first frontier popped
            # by this BFS is exactly the old visit_order[0] frontier and can
            # be selected without exploring the rest of the component.
            if not stack_index and first_frontier is not None:
                break

        if first_frontier is not None:
            path = reconstruct_known_map_path(parent, first_frontier)
            if path is not None and len(path) > 1:
                self._start_route(first_frontier, "frontier", path, raw)
                return self._advance_route(raw)

        return None

    def select_action(self, observation: AgentObservation) -> Action:
        self._physical_observation = observation
        # Reconcile the previous physical move before a pruning decision so
        # the active DFS stack includes the current cell and the last stack
        # entry is not mistakenly treated as an ancestor.
        current = observation.position
        self._initialize(current)
        self._reconcile_pending(current)
        self._pending_reconciled_step = getattr(observation, "step", None)
        self._update_pruning(observation)

        if self._evacuation_path:
            current = observation.position
            path = self._evacuation_path

            # Re-anchor if the simulator has advanced or the path was partially
            # consumed; never invent a move if the current cell is not on it.
            if path[0] != current:
                try:
                    path = path[path.index(current):]
                except ValueError:
                    self._evacuation_path = None
                    self._evacuation_target = None
                    self._evacuation_active = False
                    self._clear_route()
                    path = []

            if len(path) > 1:
                next_cell = path[1]
                # The reserved route may cross newly-pruned cells exactly once.
                if observation.known_state(next_cell) is CellState.FREE:
                    action = action_between(current, next_cell)
                    self._evacuation_path = path[1:]
                    self._evacuation_moves += 1
                    self._heading = action
                    return action

                self._evacuation_path = None
                self._evacuation_target = None
                self._evacuation_active = False
                self._clear_route()
                self._evacuation_replans += 1

            if self._evacuation_path and current == self._evacuation_target:
                self._evacuation_path = None
                self._evacuation_target = None
                self._evacuation_active = False

        return super().select_action(
            _PrunedObservationView(observation, self._pruned_cells)
        )

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update({
            "version": self.VERSION,
            "algorithm": self.name,
            "backtracking": "scheme_c_shortest_path",
            "region_pruning": "go_style_zero_liberty_pruning",
            "region_detection": "single_exterior_flood_fill_over_cumulative_observation_footprint",
            "go_liberty_rule": "capture_non_visible_cells_not_reachable_from_padded_exterior",
            "known_free_fringe_rule": "capture_unvisited_known_free_cells_without_exterior_unknown_neighbors",
            "pruning_boundary": "cumulative_observed_footprint_free_and_obstacle",
            "trajectory_boundary": "not_used_for_enclosure_detection",
            "legacy_route_loop_detection": "removed_unified_into_go_style_flood_fill",
            "legacy_route_obstacle_loop_detection": "removed_unified_into_go_style_flood_fill",
            "pruned_cell_policy": "exclude_as_exploration_target_allow_known_free_bfs_transit",
            "current_branchpoint_policy": "continue_in_place_if_current_has_unpruned_pending_branch",
            "pruned_cell_count": len(self._pruned_cells),
            "prune_events": self._prune_events,
            "prune_checks": self._prune_checks,
            "prune_full_scans": self._prune_full_scans,
            "last_zero_liberty_component_count_scope": "last_executed_full_flood_fill",
            "last_pruned_region_size": self._last_pruned_region_size,
            "total_pruned_region_cells": self._total_pruned_region_cells,
            "last_zero_liberty_component_count": self._last_zero_liberty_component_count,
            "last_pruned_unknown_count": self._last_pruned_unknown_count,
            "last_pruned_known_free_count": self._last_pruned_known_free_count,
            "total_pruned_unknown_count": self._total_pruned_unknown_count,
            "total_pruned_known_free_count": self._total_pruned_known_free_count,
            "pruning_scope": "private_known_map_and_cumulative_visibility_only",
            "return_navigation": "known_free_bfs_including_pruned_transit",
            "route_cache_invalidation": "known_free_version_with_legacy_map_version_fallback",
            "path_replan_skips_obstacle_only": self._path_replan_skips_obstacle_only,
            "post_pruning_evacuation": "shortest_bfs_to_nearest_pending_dfs_ancestor",
            "evacuation_active": self._evacuation_active,
            "evacuation_target": self._evacuation_target,
            "evacuation_events": self._evacuation_events,
            "evacuation_moves": self._evacuation_moves,
            "evacuation_replans": self._evacuation_replans,
        })
        return config
