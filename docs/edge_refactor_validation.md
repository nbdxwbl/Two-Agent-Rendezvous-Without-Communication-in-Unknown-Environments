# Edge / ExploreEdge rename and perimeter fallback validation

## Scope of change

This revision renames the two previous algorithm identities and changes only their fallback mechanism and project references:

- `algorithms/corner.py` / `Corner` -> `algorithms/edge.py` / `Edge`
- `algorithms/explore_corner.py` / `ExploreCorner` -> `algorithms/explore_edge.py` / `ExploreEdge`
- Config names, result labels, batch profiles, experiment registration, package exports, tests, and README/documentation references are updated accordingly.
- The old `corner` and `explore_corner` modules and algorithm registrations are removed. No compatibility alias is retained.

The intended design was to retain `CutDFS` pruning, shortest-path evacuation, DFS stack, pending-branch selection, and `ExploreEdge` local open-space / explored-area-boundary rules. A later paired audit found that the initial Edge implementation accidentally overrode pending-branch selection; the correction and measured impact are documented in the final section below. The unrelated `cut_dfs.py`, `shortest_backtracking_dfs.py`, DFS/BFS framework, simulator, and rendezvous rule were not modified.

## New fallback behavior

1. Normal `CutDFS` exploration and pending-branch return run first.
2. When normal exploration first returns `WAIT`, the policy builds a BFS tree over the agent's private known-FREE graph.
3. It selects the BFS-nearest reachable FREE cell cardinally adjacent to a `BOUNDARY` marker actually present in that agent's observations.
4. It follows the shortest known-map path to that cell. Known FREE PRUNED cells remain legal transit cells.
5. At the observed perimeter, it keeps the observed outer wall on its configured hand side. Left- and right-handed policies traverse a simple continuous perimeter in opposite directions (clockwise/counterclockwise from a common external view).
6. The policy does not use map width/height, coordinate extrema, ground-truth map access, or peer-agent state. If there is no reachable observed boundary access cell, it waits rather than guessing.

Known obstacles immediately adjacent (8-neighbor) to an observed outside-of-map marker may be treated as part of that same outer wall while rounding a blocked perimeter segment. Arbitrary internal obstacles are not treated as proof of the map perimeter.

## Important limitation

The opposite-direction rendezvous behavior is conditional. Both agents must reach the same simple, continuous, traversable outer loop. If the accessible perimeter is disconnected by obstacles, or if the private known map contains no reachable observed boundary access cell, opposite hand-following alone cannot guarantee rendezvous. The algorithm deliberately does not use hidden map dimensions or global coordinate extrema to bypass this information limitation.

## Tests and checks (initial perimeter-fallback revision)

- Edge/ExploreEdge focused tests: **30 passed**.
- Full project suite at that revision: **189 passed, 2 failed**.
- The same two failures were reproduced against the pristine uploaded `codes(1).zip` before this revision: **182 passed, the same 2 failed**. They are pre-existing and unrelated to this change:
  - `tests/test_audit_regressions.py::test_evacuation_excludes_old_pruning`: its `SimpleNamespace` fixture does not implement `known_state`, which the existing CutDFS observation wrapper calls.
  - `tests/test_cut_dfs_final.py::test_cut_dfs_is_registered_and_constructible_with_short_evacuation`: it expects the stale `post_pruning_evacuation` config label.
- All 17 experiment JSON profiles load successfully.
- Both batch profiles validate in list-only mode: `edge_comparison.json` expands to 12 cases; `example_batch.json` expands to 90 cases.
- Integration smoke runs completed:
  - `edge_dual_left_right.json`: `success_same_cell`, 14 steps.
  - `explore_edge_dual_left_right.json`: `success_diagonal`, 23 steps.
  - `explore_edge_random_low_32_seed2026.json`: `success_same_cell`, 111 steps.
- These three smoke runs rendezvoused during normal exploration before the perimeter fallback activated; they validate registration/configuration/integration, not full-map fallback activation.
- The fallback itself is covered by deterministic unit tests for shortest BFS approach, opposite hand-following, corner turning, outer-border obstacle detouring, no-boundary safe waiting, and paired rendezvous using incremental five-cell private observations only.

Run tests from the project root with:

```bash
python -m pytest -q
```

## New names

- `edge`, `edge_left`, `edge_right`
- `explore_edge`, `explore_edge_left`, `explore_edge_right`

Result labels use `edge_L`, `edge_R`, `explore_edge_L`, and `explore_edge_R`.


## Backtracking parity correction (Edge 1.1 / ExploreEdge 2.1)

A subsequent paired audit of 270 uploaded experiment runs found that the original Edge implementation was not a pure `CutDFS` plus fallback. Its `_select_backtrack_action()` override searched all globally visited pending-branch cells instead of using `CutDFS`'s nearest pending DFS-stack ancestor policy. As a result, even when `edge_active=false` and `edge_moves=0`, 38 of the 90 matched `edge_R__edge_L` vs `cut_dfs_R__cut_dfs_L` pairs had different action/position trajectories. The old Edge runtime config also advertised `backtracking=nearest_global_pending_branch`, while CutDFS advertised `scheme_c_shortest_path`.

This correction removes Edge's `_select_backtrack_action()` and redundant `_advance_route()` overrides. Edge now inherits both methods directly from `CutDFS`; its only behavior addition is the fallback activated after inherited CutDFS exploration returns `WAIT`. `get_config()` no longer overwrites the inherited backtracking/navigation labels. `Edge.VERSION` is `1.1`; `ExploreEdge.VERSION` is `2.1` because it inherits the corrected Edge base.

A deterministic replay of the paired `maze_corridor1_32`, seed 2026 case produced 287 steps for both CutDFS and patched Edge, with all 288 step records (including step zero) identical. The patched Edge runtime config reported `backtracking=scheme_c_shortest_path`, `edge_active=false`, and `edge_moves=0`. An additional package replay completed 26 paired cases across the first maps; all 26 patched Edge trajectories exactly matched their saved CutDFS counterparts, and neither Edge fallback activated. The replay batch was interrupted during a longer case, so this is not claimed as a full 90-case rerun. Method-identity regression tests additionally assert that Edge and ExploreEdge resolve `_select_backtrack_action` and `_advance_route` to the CutDFS implementations.

### Audit of the uploaded 270-run experiment archive

The uploaded archive contains 90 matched cases for each of CutDFS, Edge, and ExploreEdge. All 90 pairs per algorithm have actual `summary.json` outcomes with `success=true` and a success status (`success_same_cell`, `success_adjacent`, or `success_diagonal`). Thus the 100% success rate in that particular 90-case batch is genuine; it does not establish that other batches or previously observed failures are impossible. All 90 CutDFS/Edge pairs match on map fingerprint, scenario, A/B starts, headings, and step limit. In the old Edge runs, both agents reported `edge_active=false` and `edge_moves=0` in every case, yet 38 paired trajectories diverged before fallback; this is explained by the backtracking override above.

The project does not calculate or define the screenshot's OGR metric. The uploaded archive contains per-step trajectories and simulation summaries but no OGR field or OGR formula. Once CutDFS and Edge trajectories are identical in fallback-inactive cases, any deterministic OGR calculated solely from those trajectories should also be identical; the exact OGR values still require the external formula/spreadsheet to audit.


At the parity-correction revision, the full project suite reports **191 passed, 2 pre-existing failures**; Edge/ExploreEdge focused regression tests pass. The two failures are the same unchanged CutDFS tests described above.
