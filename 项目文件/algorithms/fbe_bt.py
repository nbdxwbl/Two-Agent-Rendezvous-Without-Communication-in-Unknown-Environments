"""Communication-free grid adaptation of the journal FBE-BT policy.

The frontier score and trajectory-decay mechanism follow the source project.
Navigation is adapted to discrete four-neighbour motion: a selected reachable
frontier approach cell is held as a goal until it is reached or invalidated.
"""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from math import isfinite
import os

from shapely import get_coordinates, get_exterior_ring
from shapely import LineString, Point, Polygon, set_precision
from shapely.ops import unary_union

from algorithms.base_algorithm import BaseAlgorithm
from algorithms.directional_search import action_between
from simulation.records import Action, CellState

FOUR = ((-1, 0), (1, 0), (0, -1), (0, 1))
EIGHT = FOUR + ((-1, -1), (-1, 1), (1, -1), (1, 1))


def neighbors(cell, offsets):
    for dx, dy in offsets:
        yield cell[0] + dx, cell[1] + dy


def coordinates(shape):
    """Flatten coordinates with Shapely's vectorized C-level extractor.

    Preserve the historical policy exactly: Polygon interiors are ignored;
    multipart geometries concatenate each part in its existing order.
    """
    if shape.is_empty:
        return []
    geom_type = shape.geom_type
    if geom_type == "Polygon":
        return get_coordinates(get_exterior_ring(shape)).tolist()
    if geom_type in ("MultiPolygon", "GeometryCollection"):
        return [point for part in shape.geoms for point in coordinates(part)]
    return get_coordinates(shape).tolist()


def point_to_geometry_distance(point, coords):
    """Euclidean point-to-Point/LineString distance without GEOS wrappers."""
    x, y = point
    if len(coords) == 1:
        dx = x - coords[0][0]
        dy = y - coords[0][1]
        return (dx * dx + dy * dy) ** 0.5
    best_sq = float("inf")
    for (ax, ay), (bx, by) in zip(coords, coords[1:]):
        dx = bx - ax
        dy = by - ay
        length_sq = dx * dx + dy * dy
        if length_sq == 0.0:
            t = 0.0
        else:
            t = ((x - ax) * dx + (y - ay) * dy) / length_sq
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
        px = ax + t * dx
        py = ay + t * dy
        ex = x - px
        ey = y - py
        distance_sq = ex * ex + ey * ey
        if distance_sq < best_sq:
            best_sq = distance_sq
    return best_sq ** 0.5


@lru_cache(maxsize=4096)
def disk_at(xy):
    return Point(xy).buffer(1.5)


@lru_cache(maxsize=128)
def _disk_union(points):
    """Memoize exact GEOS results for recurring ordered sample windows."""
    if len(points) == 1:
        return disk_at(points[0])
    return unary_union([disk_at(point) for point in points])


# GEOS releases the GIL during polygon unions. One shared worker bounds
# concurrency across agents and is started lazily on the first submission.
@lru_cache(maxsize=1)
def _union_worker(pid):
    # A forked batch worker must own its threads.
    return ThreadPoolExecutor(max_workers=1, thread_name_prefix="fbe-union")


class FbeBT(BaseAlgorithm):
    name = "FBE-BT"

    def __init__(self, meters_per_cell=1.5):
        self.scale = float(meters_per_cell)
        if not isfinite(self.scale) or self.scale <= 0:
            raise ValueError("meters_per_cell must be finite and positive")
        self.reset()

    def reset(self, seed=None):
        self.samples = deque()
        self.frontier_key = None
        self.boundaries = []
        self.sample_time = 2.0
        self.decay_count = 0
        self.previous = None
        self.banned = set()
        self.temporarily_banned = {}
        self.goal = None                 # persistent reachable approach cell
        self.goal_frontier = None        # stable representative of selected frontier
        # Approach cells already reached for a given frontier in the current
        # private-map version. This prevents a BT centroid between two cells
        # from making the robot alternate between the same two approaches.
        self._completed_approaches = {}
        self._completed_approach_version = -1
        self.consecutive_waits = 0
        self.last_wait_reason = None
        self.last_position = None
        self.no_progress_steps = 0
        self.last_known_map_version = -1
        self._last_action = Action.WAIT
        self._last_target = None
        # Derived-data caches are keyed only by private observation versions.
        # They do not change candidate order, path tie-breaking, or decisions.
        self._adjacency_version = -1
        self._free_adjacency = {}
        self._incremental_free_cells = set()
        self._incremental_free_version = -1
        self._frontier_cache_key = None
        self._frontier_cache = ()
        self._trace_index_cache = {}
        self._unknown_fringe = None
        self._fringe_version = None
        self._cluster_seeds = {}
        self._dirty_fringe = None
        self._last_fringe_step = None
        self._boundary_meta = {}
        # Samples added since the last trajectory-decay boundary update.
        # Existing BT frontiers have already been clipped by older samples,
        # so only this delta is needed for the next exact difference.
        self._boundary_cut_pending = []
        self._blob_descriptors = {}
        self._blob_candidate_cache_key = None
        self._blob_candidate_cache = ()

    def get_config(self):
        return {
            "version": "2.1-grid-approach-cycle-guard",
            "meters_per_cell": self.scale,
            "seconds_per_step": self.scale / 0.3,
            "semantic": "off",
            "communication": "disabled",
            "navigation": "persistent_known_free_bfs",
        }

    def sample(self, time, xy):
        # Source blob_area.py: decay before inserting the new sample.
        if len(self.samples) > 3:
            expired = []
            while self.samples and 0.003 * (time - self.samples[0][0]) > 1:
                point = self.samples.popleft()[1]
                expired.append(point)
                bucket = (int(point[0] // 1.5), int(point[1] // 1.5))
                counts = self._trace_index_cache[bucket]
                counts[point] -= 1
                if not counts[point]:
                    del counts[point]
                if not counts:
                    del self._trace_index_cache[bucket]
            # Boundaries are length-filtered whenever a decay update changes
            # them. Between expiration events their geometry is unchanged, so
            # repeating GEOS length on every trajectory sample is redundant.
            active = ([f for f in self.boundaries if self._boundary_info(f)[0] >= 1.5]
                      if expired else self.boundaries)
            generate = bool(expired) and self.decay_count % 9 == 0
            if expired and (active or generate):
                retained = [point for _, point in self.samples]
                retained_set = set(retained)
                generated_frontier = None
                cut_future = None
                if generate and any(point not in retained_set for point in expired):
                    # This full union is needed only once every nine decay
                    # events, when a new BT frontier is actually generated.
                    first = retained[0] if retained else None
                    cut_points = tuple(dict.fromkeys(p for p in retained if p != first))
                    if len(cut_points) >= 32:
                        cut_future = _union_worker(os.getpid()).submit(_disk_union, cut_points)
                    full = _disk_union(tuple(retained)) if retained else Polygon()
                    expired_unique = list(dict.fromkeys(expired))
                    expired_union = _disk_union(tuple(expired_unique))
                    lost = expired_union.difference(full)
                    frontier = set_precision(full.intersection(lost), 0.05)
                    if frontier.length >= 1.5:
                        generated_frontier = frontier
                if active:
                    first = retained[0] if retained else None
                    # The source subtracts every retained disk on every decay
                    # tick. Previous retained disks have already been
                    # subtracted from these same frontier geometries, so
                    # subtraction is associative: F\U(old)\U(delta) equals
                    # F\U(old union delta). Restrict this operation to the
                    # newly retained samples since the previous decay tick.
                    delta = [p for p in self._boundary_cut_pending
                             if p in retained_set and p != first]
                    if delta:
                        cut_delta = _disk_union(tuple(dict.fromkeys(delta)))
                        cut_bounds = cut_delta.bounds
                        clipped = []
                        for frontier_geometry in active:
                            bounds = self._boundary_info(frontier_geometry)[1]
                            if (bounds[2] < cut_bounds[0] or cut_bounds[2] < bounds[0]
                                    or bounds[3] < cut_bounds[1] or cut_bounds[3] < bounds[1]):
                                clipped.append(frontier_geometry)
                            else:
                                clipped.append(frontier_geometry.difference(cut_delta))
                        active = clipped
                if generated_frontier is not None:
                    if cut_points:
                        cut_full = cut_future.result() if cut_future else _disk_union(cut_points)
                        fb, cb = generated_frontier.bounds, cut_full.bounds
                        if not (fb[2] < cb[0] or cb[2] < fb[0] or fb[3] < cb[1] or cb[3] < fb[1]):
                            generated_frontier = generated_frontier.difference(cut_full)
                    active.append(generated_frontier)
            if expired:
                self._boundary_meta = {id(f): self._boundary_meta[id(f)] for f in active
                                       if id(f) in self._boundary_meta}
                self._boundary_cut_pending.clear()
            self.boundaries = active
            self.decay_count += 1
        bucket = (int(xy[0] // 1.5), int(xy[1] // 1.5))
        counts = self._trace_index_cache.setdefault(bucket, {})
        counts[xy] = counts.get(xy, 0) + 1
        self.samples.append((time, xy))
        self._boundary_cut_pending.append(xy)

    def _boundary_info(self, geometry):
        key = id(geometry)
        entry = self._boundary_meta.get(key)
        if entry is None:
            entry = (geometry.length, geometry.bounds, geometry)
            self._boundary_meta[key] = entry
        return entry

    def _trace_index(self):
        return self._trace_index_cache

    @staticmethod
    def inside_trace(key, trace_index):
        x, y = key
        radius = 1.5
        radius_sq = radius * radius
        bx, by = int(x // radius), int(y // radius)
        for ix in range(bx - 1, bx + 2):
            for iy in range(by - 1, by + 2):
                for cx, cy in trace_index.get((ix, iy), ()):
                    if (cx - x) ** 2 + (cy - y) ** 2 < radius_sq:
                        return True
        return False

    def metric(self, cell):
        return tuple(v * self.scale for v in cell)

    def _record_motion(self, observation):
        here = observation.position
        xy = self.metric(here)
        dt = self.scale / 0.3
        now = observation.step * dt
        previous = self.previous or xy
        while self.sample_time <= now:
            fraction = (self.sample_time - (now - dt)) / dt
            fraction = min(1.0, max(0.0, fraction))
            sample_xy = tuple(a + fraction * (b - a) for a, b in zip(previous, xy))
            self.sample(self.sample_time, sample_xy)
            self.sample_time += 2.0
        self.previous = xy
        return here, xy, now

    def _update_known_free_graph(self, observation):
        """Incrementally maintain the agent's known-free graph.

        In this simulator, observations are local and the world is static: a
        newly observed FREE cell is adjacent to the observing agent's current
        cell. Thus it joins the already reachable known-free component. Adding
        the cell and its at-most-four incident edges is equivalent to
        rebuilding the full graph from the private map, but avoids scanning
        every previously known cell after each one-cell map update.
        """
        version = getattr(observation, "known_free_version", observation.known_map_version)
        if self._incremental_free_version < 0:
            # One-time bootstrap for externally constructed observations and
            # old recordings that may not expose the latest local observation.
            if hasattr(observation, "_iter_known_items"):
                items = observation._iter_known_items()
            elif hasattr(observation, "_known"):
                items = observation._known.items()
            else:
                items = observation.known_map.items()
            free = {p for p, state in items if state is CellState.FREE}
            start = observation.position
            if start not in free:
                free.add(start)
            component = {start}
            queue = deque([start])
            while queue:
                p = queue.popleft()
                for q in neighbors(p, FOUR):
                    if q in free and q not in component:
                        component.add(q)
                        queue.append(q)
            free = component
            self._incremental_free_cells = free
            self._free_adjacency = {
                p: tuple(q for q in neighbors(p, FOUR) if q in free) for p in free
            }
            self._incremental_free_version = version
            self._adjacency_version = version
            return
        if version == self._incremental_free_version:
            return

        latest = getattr(observation, "latest_observation", None)
        if latest is None or not hasattr(latest, "cells"):
            # Compatibility fallback for minimal test doubles.
            if hasattr(observation, "_iter_known_items"):
                items = observation._iter_known_items()
            elif hasattr(observation, "_known"):
                items = observation._known.items()
            else:
                items = observation.known_map.items()
            free = {p for p, state in items if state is CellState.FREE}
            self._incremental_free_cells = free
            self._free_adjacency = {
                p: tuple(q for q in neighbors(p, FOUR) if q in free) for p in free
            }
        else:
            for cell in latest.cells:
                if cell.state is not CellState.FREE or cell.position in self._incremental_free_cells:
                    continue
                p = cell.position
                self._incremental_free_cells.add(p)
                linked = tuple(q for q in neighbors(p, FOUR) if q in self._incremental_free_cells)
                self._free_adjacency[p] = linked
                for q in linked:
                    # Rebuild this four-entry tuple in canonical FOUR order;
                    # appending would change BFS tie-breaking.
                    self._free_adjacency[q] = tuple(
                        n for n in neighbors(q, FOUR) if n in self._incremental_free_cells
                    )
        self._incremental_free_version = version
        self._adjacency_version = version

    def _nearest_approach_path(self, start, approach, centroid=None):
        """BFS only as far as the nearest candidate approach layer.

        The original full BFS selected min((depth, centroid_distance, cell))
        over all reachable approach cells. BFS can stop after completing the
        first layer containing an approach cell; all deeper cells are
        provably unable to win. Processing the whole winning layer preserves
        the original tie-break exactly.
        """
        targets = approach if isinstance(approach, (set, frozenset)) else set(approach)
        if not targets or (len(targets) == 1 and start in targets):
            return None, None
        parent = {start: None}
        queue = deque([start])
        found = []
        adjacency = self._free_adjacency
        while queue:
            layer_size = len(queue)
            for _ in range(layer_size):
                p = queue.popleft()
                for q in adjacency.get(p, ()):
                    if q in parent:
                        continue
                    parent[q] = p
                    queue.append(q)
                    if q in targets and q != start:
                        found.append(q)
            if found:
                if centroid is None:
                    dest = min(found)
                else:
                    cx, cy = centroid
                    scale = self.scale
                    dest = min(found, key=lambda p: (
                        (p[0] * scale - cx) ** 2 + (p[1] * scale - cy) ** 2, p
                    ))
                cursor = dest
                while parent[cursor] != start:
                    cursor = parent[cursor]
                return dest, cursor
        return None, None

    def _path_to_goal(self, start, goal):
        """Return the first hop on a shortest known-free path to goal."""
        if goal == start:
            return None
        parent = {start: None}
        queue = deque([start])
        adjacency = self._free_adjacency
        while queue:
            p = queue.popleft()
            for q in adjacency.get(p, ()):
                if q in parent:
                    continue
                parent[q] = p
                if q == goal:
                    cursor = goal
                    while parent[cursor] != start:
                        cursor = parent[cursor]
                    return cursor
                queue.append(q)
        return None

    def _reachable_free_tree(self, observation):
        here = observation.position
        parent = {here: None}
        depth = {here: 0}
        queue = deque([here])
        # The known-free graph changes much less often than the agent moves.
        # Build its ordered adjacency lists once per known_free_version, then
        # retain the exact FOUR-neighbour BFS traversal/tie-breaking order.
        version = getattr(observation, "known_free_version", observation.known_map_version)
        if version != self._adjacency_version:
            if hasattr(observation, "_iter_known_items"):
                known_items = observation._iter_known_items()
            elif hasattr(observation, "_known"):
                known_items = observation._known.items()
            else:
                known_items = observation.known_map.items()
            free_cells = {
                position for position, state in known_items
                if state is CellState.FREE
            }
            self._free_adjacency = {
                position: tuple(q for q in neighbors(position, FOUR) if q in free_cells)
                for position in free_cells
            }
            self._adjacency_version = version
        adjacency = self._free_adjacency
        while queue:
            p = queue.popleft()
            for q in adjacency.get(p, ()):
                if q not in parent:
                    parent[q] = p
                    depth[q] = depth[p] + 1
                    queue.append(q)
        return parent, depth

    def find_frontiers(self, observation, parent, depth):
        # The reachable component and private map are unchanged across many
        # moves. Frontier clustering/geometry depends on those values, not on
        # the current root or BFS depth, so cache it without changing ordering.
        component = (self._incremental_free_version if parent is self._incremental_free_cells
                     else frozenset(parent))
        cache_key = (observation.known_map_version, component)
        if cache_key == self._frontier_cache_key:
            return list(self._frontier_cache)
        result = self._find_frontiers_uncached(observation, parent, depth)
        self._frontier_cache_key = cache_key
        self._frontier_cache = tuple(result)
        return list(result)

    def _find_frontiers_uncached(self, observation, parent, depth):
        # UNKNOWN is represented by None in AgentObservation. Keep enum support
        # for compatibility with older fixtures/recordings.
        version = observation.known_map_version
        if (parent is self._incremental_free_cells and self._unknown_fringe is not None
                and self._fringe_version == version):
            unknown = self._unknown_fringe
        else:
            unknown = set()
            for p in parent:
                for q in neighbors(p, FOUR):
                    state = observation.known_state(q)
                    if state is None or state is CellState.UNKNOWN:
                        unknown.add(q)
            if parent is self._incremental_free_cells:
                self._unknown_fringe = unknown
                self._fringe_version = version

        old_seeds = self._cluster_seeds
        dirty = self._dirty_fringe if parent is self._incremental_free_cells else None
        self._dirty_fringe = None
        self._cluster_seeds = {}
        ordinary = []
        # frontier_search.cpp traverses the costmap's linear cell array and
        # uses a fixed nhood8 order. Never iterate a Python set here: doing so
        # changes which initial frontier cell is omitted from Marker.points,
        # and can change centroid, score, and tie-breaking between runs.
        pending = set(unknown)
        seed_order = sorted(unknown, key=lambda p: (p[1], p[0]))
        for seed in seed_order:
            if seed not in pending:
                continue
            previous = old_seeds.get(seed)
            if previous is not None and dirty is not None and previous["cells"].isdisjoint(dirty):
                pending.difference_update(previous["cells"])
                ordinary.append(previous)
                self._cluster_seeds[seed] = previous
                continue
            pending.remove(seed)
            queue = deque([seed])
            cells = [seed]
            while queue:
                current = queue.popleft()
                for q in neighbors(current, EIGHT):
                    if q in pending:
                        pending.remove(q)
                        cells.append(q)
                        queue.append(q)

            # The C++ Frontier.size includes the initial cell, while its
            # published Marker.points deliberately omits that initial cell.
            # The source marker omits its initial frontier cell. At this
            # coarse 1.5 m/cell scale a singleton can pass the source physical
            # size threshold but yield an empty marker; use a point proxy as
            # an explicit raster-resolution adaptation.
            if len(cells) * self.scale < 1.5:
                continue
            # Seed and neighbour order fully determine the marker sequence.
            cluster = frozenset(cells)
            points = tuple(self.metric(p) for p in (cells[1:] or [seed]))
            line = LineString(points) if len(points) > 1 else Point(points[0])
            center = line.centroid
            centroid = center.x, center.y
            representative = min(cells)
            approach = {q for p in cells for q in neighbors(p, FOUR) if q in parent}
            if approach:
                ordinary.append({
                    "geometry": line,
                    "centroid": centroid,
                    "distance_points": tuple(points),
                    "length": len(points) * self.scale,
                    "approach": approach,
                    "cells": cluster,
                    "representative": representative,
                    "kind": "ordinary",
                })
                self._cluster_seeds[seed] = ordinary[-1]

        return ordinary

    def _frontier_candidates(self, observation, parent, depth, xy, *, defer_distance=False):
        candidates = []
        trace_index = self._trace_index()
        ordinary = self.find_frontiers(observation, parent, depth)
        suppressed = []
        query_point = Point(xy)

        # Trajectory-decay frontiers are kept separate from ordinary map
        # frontiers, as in the source controller.
        for item in ordinary:
            # On coarse grids, centroid-only suppression can hide a large
            # frontier whose other cells are still unknown. Retire it only
            # when every frontier cell is inside the trajectory union.
            if item["representative"] not in self.banned and item["cells"] and all(
                self.inside_trace(self.metric(cell), trace_index) for cell in item["cells"]
            ):
                self.banned.add(item["representative"])
            # GEOS computes point-to-line distance in native code. The
            # previous Python segment loop revisited every segment of every
            # frontier on every decision; use the already cached geometry.
            candidate = dict(item)
            if not defer_distance:
                self._score(candidate, query_point)
            if item["representative"] in self.banned:
                suppressed.append(candidate)
            else:
                candidates.append(candidate)

        boundary_key = tuple(id(boundary) for boundary in self.boundaries)
        if boundary_key != self._blob_candidate_cache_key:
            blob_items = []
            descriptors = {}
            for boundary in self.boundaries:
                identity = id(boundary)
                entry = self._blob_descriptors.get(identity)
                if entry is None:
                    if boundary.geom_type in ("LineString", "MultiLineString", "MultiPoint"):
                        coords = get_coordinates(boundary)
                    else:
                        coords = coordinates(boundary)
                    item = None
                    if len(coords) >= 2:
                        line = LineString(coords)
                        center = line.centroid
                        cx, cy = center.x, center.y
                        item = {
                            "geometry": line,
                            "centroid": (cx, cy),
                            "distance_points": tuple(get_coordinates(line).tolist()),
                            "length": line.length,
                            "representative": ("blob", round(cx, 3), round(cy, 3)),
                        }
                    # Retain a strong reference for as long as the identity
                    # is an active key. Empty descriptors are cacheable too.
                    entry = (boundary, item)
                descriptors[identity] = entry
                if entry[1] is not None:
                    blob_items.append(entry[1])
            self._blob_descriptors = descriptors
            self._blob_candidate_cache_key = boundary_key
            self._blob_candidate_cache = tuple(blob_items)
        # The normal grid adapter previously assigned depth 1 to *every*
        # known-free cell except here. Keep that membership for goal locking.
        blob_approach = parent if depth is None else {p for p, d in depth.items() if d == 1}
        if blob_approach and (depth is not None or len(parent) > 1):
            for item in self._blob_candidate_cache:
                key = item["centroid"]
                if self.inside_trace(key, trace_index):
                    continue
                candidate = {
                    **item,
                    "approach": blob_approach,
                    "cells": frozenset(),
                    "kind": "blob",
                }
                if not defer_distance:
                    self._score(candidate, query_point)
                candidates.append(candidate)
        # A centroid/trace suppression must never strand the robot when every
        # remaining ordinary frontier is suppressed. Re-enable the best such
        # frontier as a last-resort local recovery, without changing its score.
        if not candidates and suppressed:
            fallback = max(suppressed, key=lambda item: self._score(item, query_point))
            self.banned.discard(fallback["representative"])
            candidates.append(fallback)
        return candidates

    @staticmethod
    def _score(candidate, point):
        if "score" not in candidate:
            distance = candidate["geometry"].distance(point)
            candidate["distance"] = distance
            candidate["score"] = candidate["length"] - 3.0 * distance
        return candidate["score"]

    def _path_action(self, here, dest, parent):
        if dest == here:
            return None
        cursor = dest
        while parent.get(cursor) != here:
            cursor = parent.get(cursor)
            if cursor is None:
                return None
        return action_between(here, cursor)

    def _rebuild_frontier_state(self, observation, xy):
        """Recompute private frontiers from the full known map as a safe fallback.

        Incremental fringe/cluster caches are an optimization only. If they
        produce no candidate, rebuild once from authoritative private map
        state before allowing a WAIT decision. This does not expose hidden map
        data and does not alter the frontier scoring rule.
        """
        self._unknown_fringe = None
        self._fringe_version = None
        self._dirty_fringe = None
        self._cluster_seeds = {}
        self._frontier_cache_key = None
        self._frontier_cache = ()
        known_free = {
            position for position, state in observation.known_map.items()
            if state is CellState.FREE
        }
        here = observation.position
        known_free.add(here)
        parent = {here: None}
        queue = deque([here])
        while queue:
            p = queue.popleft()
            for q in neighbors(p, FOUR):
                if q in known_free and q not in parent:
                    parent[q] = p
                    queue.append(q)
        self._incremental_free_cells = set(parent)
        self._free_adjacency = {
            p: tuple(q for q in neighbors(p, FOUR) if q in parent)
            for p in parent
        }
        self._incremental_free_version = observation.known_free_version
        self._adjacency_version = observation.known_free_version
        return self._frontier_candidates(
            observation, self._incremental_free_cells, None, xy,
            defer_distance=True,
        )

    def select_action(self, observation):
        previous_position = self.last_position
        here, xy, now = self._record_motion(observation)
        self._update_known_free_graph(observation)

        # A new local-map observation may reveal a genuinely new part of a
        # frontier, so approach exclusions are scoped to one map version.
        if observation.known_map_version != self._completed_approach_version:
            self._completed_approaches.clear()
            self._completed_approach_version = observation.known_map_version

        # The previous goal is the cell we have just reached. For a BT blob,
        # the next nearest approach may otherwise be the cell we just left,
        # producing a deterministic two-cell ping-pong around the centroid.
        reached_frontier = None
        if self.goal is not None and self.goal == here and self.goal_frontier is not None:
            reached_frontier = self.goal_frontier
            reached = self._completed_approaches.setdefault(reached_frontier, set())
            reached.add(here)
            if previous_position is not None and previous_position != here:
                reached.add(previous_position)
            self.goal = None
            self.goal_frontier = None
        free_cells = self._incremental_free_cells
        latest = getattr(observation, "latest_observation", None)
        version = observation.known_map_version
        if (self._unknown_fringe is not None and self._fringe_version != version
                and latest is not None and self._last_fringe_step == observation.step - 1):
            affected = {cell.position for cell in latest.cells}
            affected.update(q for cell in latest.cells for q in neighbors(cell.position, FOUR))
            # A new fringe cell can merge clusters across an 8-neighbour
            # edge. New free cells can also change adjacent approach sets.
            self._dirty_fringe = affected.union(
                q for p in affected for q in neighbors(p, EIGHT)
            )
            for q in affected:
                state = observation.known_state(q)
                if ((state is None or state is CellState.UNKNOWN)
                        and any(p in free_cells for p in neighbors(q, FOUR))):
                    self._unknown_fringe.add(q)
                else:
                    self._unknown_fringe.discard(q)
            self._fringe_version = version
        self._last_fringe_step = observation.step
        parent = free_cells
        candidates = self._frontier_candidates(observation, parent, None, xy, defer_distance=True)
        if not candidates:
            # A stale incremental fringe cache must not strand an agent when
            # the authoritative private map still contains a reachable frontier.
            candidates = self._rebuild_frontier_state(observation, xy)
            parent = self._incremental_free_cells
        candidates = [
            candidate for candidate in candidates
            if observation.step >= self.temporarily_banned.get(candidate["representative"], -1)
        ]
        if self._completed_approaches:
            filtered = []
            for candidate in candidates:
                reached = self._completed_approaches.get(candidate["representative"])
                if reached:
                    remaining = candidate["approach"] - reached
                    if not remaining:
                        continue
                    candidate = dict(candidate)
                    candidate["approach"] = remaining
                filtered.append(candidate)
            candidates = filtered

        # Track true lack of displacement, not Euclidean distance to a moving
        # frontier centroid. This avoids declaring a valid detour "stuck".
        if self.last_position == here and self._last_action is not Action.WAIT:
            self.no_progress_steps += 1
        else:
            self.no_progress_steps = 0
        self.last_position = here

        # Keep the selected approach cell while it remains reachable and is
        # still adjacent to a live frontier. This is the discrete analogue of
        # the source move_base goal persistence.
        active = None
        if self.goal is not None and self.goal in parent and self.goal != here:
            for candidate in candidates:
                if self.goal in candidate["approach"]:
                    active = candidate
                    break

        first_hop = None
        if active is None:
            self.goal = None
            self.goal_frontier = None
            usable = []
            for candidate in candidates:
                approaches = candidate["approach"]
                if not any(p in parent and p != here for p in approaches):
                    continue
                usable.append(candidate)
            if not usable:
                # A centroid can be geometrically close while its only
                # reachable approach cell is the robot's current cell. The
                # source controller keeps retrying/re-evaluating frontiers;
                # it does not permanently park the robot. First release
                # temporary suppressions and retry once against the same
                # private map. If no distinct known-free approach exists,
                # WAIT is the only legal action under the no-unknown-move
                # grid model (the next observation may invalidate the stale
                # frontier).
                if self.temporarily_banned:
                    self.temporarily_banned.clear()
                    for candidate in candidates:
                        approaches = candidate["approach"]
                        if any(p in parent and p != here for p in approaches):
                            usable.append(candidate)
                if not usable:
                    self._last_action = Action.WAIT
                    self.last_wait_reason = "no_reachable_frontier_approach"
                    self.consecutive_waits += 1
                    self.goal = None
                    self.goal_frontier = None
                    return Action.WAIT
            # Python max is stable: equal scores preserve the source ordering
            # (ordinary frontiers before blobbing frontiers).
            query_point = Point(xy)
            active = max(usable, key=lambda item: self._score(item, query_point))
            centroid = active.get("centroid") or (
                active["geometry"].centroid.x,
                active["geometry"].centroid.y,
            )
            self.goal, first_hop = self._nearest_approach_path(here, active["approach"], centroid)
            if self.goal is None:
                self._last_action = Action.WAIT
                self.last_wait_reason = "frontier_has_no_distinct_approach"
                self.consecutive_waits += 1
                return Action.WAIT
            self.goal_frontier = active["representative"]
            self.no_progress_steps = 0

        # If the same target cannot be approached for several decisions and
        # no map update explains it, temporarily retire that frontier. A map
        # update clears the retirement so newly discovered routes can revive it.
        if observation.known_map_version != self.last_known_map_version:
            self.no_progress_steps = 0
            self.temporarily_banned.clear()
            self.last_known_map_version = observation.known_map_version
        if self.no_progress_steps >= 4:
            self.temporarily_banned[active["representative"]] = observation.step + 4
            self.goal = None
            self.goal_frontier = None
            self.no_progress_steps = 0
            self._last_action = Action.WAIT
            return Action.WAIT

        next_cell = first_hop if first_hop is not None else self._path_to_goal(here, self.goal)
        action = action_between(here, next_cell) if next_cell is not None else None
        if action is None:
            # Rebuild once before waiting: the path cache may be stale after a
            # newly observed free cell or a frontier merge.
            self._last_action = Action.WAIT
            self.last_wait_reason = "goal_path_missing"
            self.consecutive_waits += 1
            self.goal = None
            self.goal_frontier = None
            return Action.WAIT

        self.consecutive_waits = 0
        self.last_wait_reason = None
        self._last_action = action
        self._last_target = self.goal
        return action
