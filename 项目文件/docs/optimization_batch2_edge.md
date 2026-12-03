# 2026-11-23 Optimization Batch 2: Edge outer-face state maintenance

## Scope

This batch targets the Edge fallback perimeter implementation and the inherited
ExploreEdge path only. `away.py` is treated as a retired proposal: it was not
modified, and no Away-specific mechanism or configuration was added. The shared
Edge base changes are inherited by subclasses in the normal Python MRO.

The optimization preserves the existing deterministic outer-face definition:

- the trace state is `(x, y, incoming_heading)`;
- the underlying trace uses left/forward/right/backward successor priority;
- right-handed巡航 uses the reversed sequence of the same traced orbit;
- the canonical seed remains the existing row-major first FREE cell on the
  connected production path;
- full rebuilding remains the reference fallback for cases where local
  equivalence cannot be established.

## Changes

### 1. Heading-aware cycle re-entry

The former position-only `position -> first_index` lookup was ambiguous when a
coordinate appeared more than once in a directed walk, especially at
articulation cells. Edge now maintains an additional `(position, incoming
heading) -> cycle_index` view.

For left-handed traversal, the incoming heading is the heading stored by the
original trace state. For the reversed right-handed traversal, the incoming
heading is derived from the reversed predecessor edge (the opposite of the
original successor heading). The ordinary cruise cursor remains the fast path;
the state lookup is used only when attaching or re-attaching to a cycle.

If no heading match exists, the old position-first fallback remains available.

### 2. Mask-local Numba scratch arrays

The Numba trace now stores coordinates relative to the FREE raster origin.
Generation maps are allocated with the raster shape rather than with absolute
map coordinates. This:

- supports negative and large absolute map coordinates without disabling the
  Numba path;
- avoids scratch-array dimensions being inflated by an absolute coordinate
  offset;
- avoids copying old generation maps when the raster shape changes, because
  every trace receives a fresh generation stamp.

The public cycle sequence and position indexes translate back to absolute
coordinates at their boundary.

### 3. Adaptive trace-state buffer

The old implementation eagerly allocated `4 * |FREE|` states. The new code
starts with a `|FREE|` buffer and doubles it only when the actual trace exceeds
capacity, up to the proven `4 * |FREE|` state-space bound. Overflow attempts are
retried with a fresh generation stamp. A defensive Python fallback remains if
the theoretical bound is unexpectedly exhausted.

### 4. Geometric FREE-raster growth

When a newly observed FREE cell crosses the current raster bounds, the raster
now grows geometrically on the affected axes instead of allocating an exact
new bounding rectangle for every expansion. Existing data is copied once per
capacity expansion. The connected FREE and lazy exterior views are rebound to
the new allocation.

A raster resize still triggers a full trace rebuild; the incremental suffix
path is used only when the mask shape and origin remain unchanged.

### 5. Exact local transition comparison and suffix retracing

The previous invalidation rule rebuilt the complete trace whenever any new FREE
cell was observed. The new production path uses the old trace's generation maps
to inspect only states at old FREE cells cardinally adjacent to the added cells.
For each affected `(position, heading)` state, it compares the cached successor
with the successor selected under the updated FREE set.

There are three outcomes:

1. No old trace transition changed: reuse the existing trace exactly.
2. One or more transitions changed: find the earliest changed state and
   retrace only the suffix, retaining the unchanged prefix and marking it into
   the new generation map.
3. The canonical seed changed, the raster resized, FREE connectivity is not
   proven, a FREE cell was removed, or the fast path is unavailable: use the
   original complete rebuild.

This is a conservative update. It does not assume that a cell being adjacent to
the contour necessarily changes a successor; the actual priority-selected
successor is compared. It also does not alter the physical map or the known-FREE
set semantics.

## Validation

### Targeted tests

- `tests/test_edge_cycle_state_index.py`: 13 passed. Covers left/right heading
  indexes, Numba/Python trace parity, repeated-coordinate re-entry, safe reuse
  when no successor changes, suffix retracing, geometric raster growth, and
  sequential incremental updates against fresh full rebuilds.
- Edge/ExploreEdge focused suite: 89 passed, 3 deselected. The three deselected
  tests are legacy tests that refer to removed `_edge_graph` /
  `_edge_cruise_stack` structures or an obsolete uploaded trajectory expectation;
  they also fail on the unmodified baseline package.
- Optional dependency regression: passed.

### Differential behavior tests

- 150 paired random-map behavior cases across DFS, BFS, CutDFS, Edge, and
  ExploreEdge: zero action/position/status trace differences from the baseline.
- 800 sequential FREE-cell additions across 80 generated connected shapes and
  both handedness modes: zero differences in cycle positions, position indexes,
  or heading-aware state indexes versus a fresh full rebuild.
- `maze512-16-3.map`, starts `(199,370)` / `(467,69)`, right/left, seed 2026,
  30,000 rounds: baseline and optimized action/position/status SHA-256 digests
  are identical. Both runs reach the same 30,000-round limit in this comparison.

### Large-map diagnostic

On the 50,000-round `maze512-16-3.map` Edge/Edge diagnostic, the simulation
reached `success_adjacent` at round 48,747. The optimized trace buffer ended at
83,950 states versus 335,800 in the baseline implementation (75% less
state-buffer capacity). Agent A performed 12,871 suffix updates and avoided
288,287,248 repeated successor-selection checks by preserving trace prefixes;
296,122,527 successor checks were performed on retraced suffixes. These are
algorithmic counters, not a wall-clock speedup claim. Repeated wall-clock runs
showed enough environmental variance that no fixed overall acceleration factor
is claimed for this batch.

### Full test suite

The current full suite reports 330 passed / 226 failed. The exact set of 226
failing test names matches the original uploaded baseline (316 passed / 226
failed); this batch introduced no new full-suite failures. The remaining failures
are existing test-contract or semantics mismatches outside this Edge-only batch
and are recorded for a separate test-cleanup batch.

## Deliberate limitations

- This batch does not implement a general dynamic planar-graph data structure;
  it performs exact local successor checks and suffix retracing.
- Raster expansion and canonical-seed changes still use full rebuilding.
- Pure-Python fallback retains conservative full-rebuild behavior when it cannot
  establish the Numba trace metadata needed for suffix maintenance.
- No changes were made to CutDFS, DFS stack/BFS behavior, Away-specific code, or
  algorithm selection/configuration.
