# Optimization batch 3: CutDFS route-cache invalidation

## Scope

This batch narrows CutDFS route-cache invalidation to the graph actually used by
its BFS planner. It does not change DFS branch selection, pruning, evacuation
target selection, route neighbor order, or rendezvous behavior. Away is a retired
proposal and is not a target of this work.

## Changes

### 1. Separate known-map and known-FREE versions

`Agent` now maintains two monotonic counters:

- `known_map_version`: increments when a previously unknown cell becomes known,
  whether it is FREE or OBSTACLE. CutDFS pruning/topology scans continue to use
  this counter.
- `known_free_version`: increments only when membership in the known-FREE graph
  changes. CutDFS route BFS cache invalidation uses this narrower counter.

`AgentObservation` exposes `known_free_version`. Its constructor defaults this
field to `known_map_version` when older callers do not supply it, preserving the
old invalidation behavior for legacy observation adapters and test doubles.

### 2. Keep an existing route after obstacle-only discoveries

A route is planned only over confirmed known-FREE cells. Discovering an
additional obstacle elsewhere cannot add a shorter path or invalidate an
already known-FREE route. Therefore, `_advance_route` no longer replans solely
because `known_map_version` changed. It replans when:

- the current path is missing or no longer anchored at the current position;
- `known_free_version` changes;
- existing route-target validation fails.

A new FREE cell still invalidates the cache, because it can introduce a shorter
known route. Legacy observation adapters fall back to `known_map_version`.

The diagnostic `path_replan_skips_obstacle_only` counts valid-route decisions
where the known map changed but the known-FREE graph did not.

### 3. Reuse Numba BFS direction arrays

The relative neighbor order is fixed for a given heading and handedness. The
four-element `dx` and `dy` arrays are now cached per heading and reused between
route replans instead of allocating two NumPy arrays for every BFS call. The
FIFO queue, parent, generation-stamp, and path buffers retain their existing
implementation and exact ordering.

## Validation

### Focused tests

- Agent version tracking: new FREE increments both versions; obstacle-only
  discovery increments only `known_map_version`.
- Legacy `AgentObservation` construction: omitted `known_free_version` falls
  back to `known_map_version`.
- CutDFS route cache: obstacle-only discovery does not call BFS; new FREE
  discovery does call BFS.
- Route start: stores the known-FREE version used by the planner.
- Numba direction arrays: repeated BFS calls reuse the same array objects.
- Existing CutDFS incremental pruning, integration, and Numba BFS tests.

Result: 25 focused tests passed.

### Trace parity

On `maze512-16-3.map`, starts `(199,370)` and `(467,69)`, handedness right/left,
seed 2026, and 15,000 rounds, the complete step-record SHA-256 was identical
between the batch-1 baseline and this batch. Both runs timed out at the same
round and reported the same route-replan counts (A=137, B=650). This map/run did
not contain an obstacle-only route invalidation to skip.

Across 30 seeded 12x12 random maps (up to 1,000 rounds each), the combined
step-record digest was identical to baseline. The optimized run recorded one
obstacle-only replan skip and one fewer BFS route replan (2 to 1 combined).
Repeated wall-clock runs were approximately 0.546 s baseline and 0.530 s after
optimization. This is a small sample and is not evidence of a universal speedup.

### Full test suite

- Batch-1 baseline: 330 passed, 226 failed.
- After batch 3: 337 passed, 226 failed.
- The 226 failing test IDs are identical between the two runs.

The unchanged failures include pre-existing stale test contracts for constructor
arguments, legacy Edge data structures, an old pruning-view expectation, and
batch naming. They were not modified in this batch.

## Files changed

- `simulation/agent.py`
- `simulation/records.py`
- `algorithms/cut_dfs.py`
- `tests/test_agents.py`
- `tests/test_cut_route_version_cache.py` (new)

## Limitations and next work

The obstacle-only invalidation optimization is correctness-safe under the
project's static-map model. Its runtime benefit depends on how often an agent
learns new obstacles while following a cached route without simultaneously
learning new FREE cells. The current 512x512 reference run did not exercise
that case; the synthetic regression test does. Further work should profile
CutDFS's Python BFS in `_select_backtrack_action` and the multi-goal evacuation
BFS separately before changing their implementation or tie behavior.
