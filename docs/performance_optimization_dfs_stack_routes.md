# DFS Stack and Exact Route-BFS Optimization

Date: 2026-11-23

## Scope

This pass targets the shared DFS base used by CutDFS, Edge, and ExploreEdge. It
also accelerates CutDFS's repeated shortest-path re-planning. The search policy,
pruning semantics, route target priority, BFS neighbor order, and rendezvous
rules are unchanged.

## 1. O(1) DFS stack reconciliation

The ordered Python list remains the canonical DFS stack. A private
`position -> stack index` dictionary is maintained in parallel. Common cases
now avoid linear list operations:

- If the current cell is already the stack top, no membership search is done.
- A normal physical backtrack recognizes the expected parent at `stack[-2]`
  and truncates one item directly.
- Exceptional re-anchoring and route truncation use the index dictionary.
- Stack replacement, append, and suffix truncation go through synchronized
  helpers. If external tests/extensions replace `_stack` directly, the index
  is lazily rebuilt for compatibility.

This removes the O(stack-depth) membership/index scans from normal decisions.

## 2. Avoid duplicate pending reconciliation

CutDFS must reconcile the previous physical move before its pruning pass. The
inherited DFS method previously reconciled the same observation again when
control returned through the ShortestBacktrackingDFS method chain. CutDFS now
marks the observation step it has reconciled; the base DFS skips only that
same-step duplicate. Lightweight external observations without a step field
retain the original safe reconciliation path.

## 3. Exact compiled BFS for CutDFS route replanning

The original route planner reruns a target-terminating BFS whenever the known
map version changes. This behavior is retained because a changed map version
can coincide with a changed heading and alter equal-length route tie-breaking.
No speculative route reuse is performed.

Instead, the exact BFS is accelerated:

- A dense raster is built only from the agent's private known-FREE set.
- Newly observed FREE cells update the raster incrementally; the raster grows
  geometrically when the observed bounding box expands.
- Reusable integer queue, parent, visited-generation, and path buffers avoid
  per-search Python dictionary/tuple allocation.
- A Numba-compiled FIFO BFS expands neighbors in the exact existing
  `relative_action_order(heading, handedness)` sequence and stops on first
  discovery of the target, matching the reference BFS tie behavior.
- If Numba/NumPy is unavailable, the original pure-Python BFS remains the
  fallback. The implementation does not inspect the true map dimensions or
  unobserved terrain.

The path result is reconstructed in the same start-to-goal order as the
reference implementation.

## Validation

- 80 random graph/path comparisons: compiled BFS path exactly equals
  `known_free_shortest_path`, including handedness and heading variations.
- 10,000-step paired CutDFS trajectory: SHA-256 identical to the pre-change
  baseline.
- 10,000-step paired Edge trajectory: SHA-256 identical to the pre-change
  baseline.
- 20,000-step CutDFS and Edge tests: same step count, status, stack sizes,
  path-replan counts, and pruning scan counts as baseline.
- A 50,000-round Edge/Edge run on `maze512-16-3.map` completed successfully at
  round 48,747 in 18.436 seconds. Agent A entered the Edge fallback; Agent B
  remained in inherited CutDFS exploration until rendezvous.
- Focused regression tests cover stack-index synchronization, direct-parent
  backtracking, route BFS tie equivalence, and raster growth.

## Performance measurements

All comparisons used `maze512-16-3.map` (512x512), starts `(199,370)` and
`(467,69)`, right/left handedness, algorithm seed 2026, `retain_history=False`,
and the same 20,000-round limit. The baseline was the immediately preceding
`rendezvous_edge_cruise_fixed.zip`; the optimized build includes the earlier
Greedy/Info/Cut/Edge/ExploreEdge work.

| Pair | Baseline | Optimized | Speedup |
|---|---:|---:|---:|
| CutDFS / CutDFS | 31.476 s | 5.698 s | 5.52x |
| Edge / Edge | 29.565 s | 5.581 s | 5.30x |

The 20,000-round tests had not yet activated Edge fallback; they measure the
inherited DFS/Cut route-search cost. The 48,747-round run separately verifies a
real Edge fallback transition and successful rendezvous. It is not a 50,000-
round baseline comparison.

## Full test suite

- Baseline: 226 failed, 311 passed.
- Optimized: 226 failed, 316 passed.
- The set of 226 pre-existing failing test names is identical; five new tests
  pass and no new failure was introduced.
