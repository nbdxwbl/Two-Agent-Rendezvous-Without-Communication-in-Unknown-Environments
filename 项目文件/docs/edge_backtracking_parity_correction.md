# Edge / ExploreEdge backtracking parity correction

## Summary

The uploaded 270-run experiment archive was audited at the per-run `summary.json` and `trajectory.csv` level. The 90-case CutDFS success rate of 100% in this particular batch is genuine. However, the original Edge implementation was not equivalent to `CutDFS` plus a completion-time perimeter fallback: it overrode the backtracking target selection and therefore changed exploration trajectories even when the fallback never activated.

The code has been corrected so `Edge` inherits `CutDFS` backtracking and route advancement unchanged. The batch manager now reports simulation rendezvous outcomes separately from runner/execution errors.

## Findings from the uploaded experiment archive

The archive contains 270 runs:

| Algorithm pair | Runs | `success=true` | Success statuses |
|---|---:|---:|---|
| `cut_dfs_R__cut_dfs_L` | 90 | 90 | 50 adjacent, 33 same-cell, 7 diagonal |
| `edge_R__edge_L` | 90 | 90 | 48 adjacent, 33 same-cell, 9 diagonal |
| `explore_edge_R__explore_edge_L` | 90 | 90 | 48 adjacent, 35 same-cell, 7 diagonal |

For all 90 CutDFS/Edge pairs, the map fingerprint, scenario ID, A/B start positions, initial headings, and step limit matched. The old Edge runtime metadata showed `edge_active=false` and `edge_moves=0` for both agents in every one of those 90 runs. The perimeter fallback therefore did not execute in this batch.

Despite that, the old CutDFS and Edge action/position trajectories were identical in only 52 pairs; 38 pairs diverged before the fallback. The old Edge config advertised `backtracking=nearest_global_pending_branch`, while CutDFS advertised `backtracking=scheme_c_shortest_path` and `stack_target_policy=nearest_pending_ancestor_branch`.

| Metric | CutDFS | Old Edge |
|---|---:|---:|
| Mean rendezvous steps | 288.567 | 291.811 |
| Trajectories identical to paired CutDFS | — | 52 / 90 |
| Trajectories different from paired CutDFS | — | 38 / 90 |
| Fallback active cases | — | 0 / 90 |
| Fallback moves | — | 0 |

This explains why OGR and step metrics differed even though the perimeter fallback was inactive: Edge was using a different branch-return policy before fallback.

## Code correction

Changes:

1. Removed `Edge._select_backtrack_action()`. It previously searched all globally visited pending-branch cells, bypassing CutDFS's active DFS-stack ancestor selection.
2. Removed the redundant `Edge._advance_route()` override. CutDFS already navigates on the physical known-FREE map and applies pruning only to target eligibility.
3. Removed Edge's incorrect `backtracking=nearest_global_pending_branch` and custom return-navigation labels from `get_config()`. The inherited CutDFS metadata is now preserved.
4. Edge's only additional behavior is still the perimeter fallback, activated after inherited `CutDFS.select_action()` returns `WAIT`.
5. Bumped `Edge.VERSION` to `1.1` and `ExploreEdge.VERSION` to `2.1` so new result metadata distinguishes the corrected behavior.
6. Updated batch reporting. `success` and `status` remain the simulation outcome; `execution_status` and `batch_status` describe whether a run actually completed. Batch summaries now separately record simulation successes, simulation failures, unknown outcomes, execution errors, and the success rate among known simulation outcomes.

## Post-fix validation

- `Edge._select_backtrack_action is CutDFS._select_backtrack_action` and `Edge._advance_route is CutDFS._advance_route` are asserted by regression tests.
- The same inheritance assertions are made for `ExploreEdge`.
- A deterministic replay of `maze_corridor1_32`, seed `2026`, produced 287 steps for both CutDFS and patched Edge. All 288 `StepRecord`s (including step zero) were identical. Both Edge fallback flags remained false and both fallback move counters remained zero.
- An additional package replay completed 26 paired cases across the first maps; all 26 patched Edge trajectories exactly matched their saved CutDFS counterparts, and no fallback activated. The replay was interrupted during a longer case; this report does not claim a complete 90-case post-fix rerun.
- Batch profiles still expand correctly: `edge_comparison.json` -> 12 cases; `example_batch.json` -> 90 cases.
- Focused Edge/ExploreEdge/batch-manager tests: 21 passed.
- Full project suite: 191 passed, 2 pre-existing CutDFS test failures. The failures are unchanged and unrelated to this patch:
  - `tests/test_audit_regressions.py::test_evacuation_excludes_old_pruning` uses a `SimpleNamespace` fixture without `known_state`, which the existing CutDFS observation wrapper calls.
  - `tests/test_cut_dfs_final.py::test_cut_dfs_is_registered_and_constructible_with_short_evacuation` expects a stale `post_pruning_evacuation` config label.

## OGR limitation

The current project does not implement or define OGR. The uploaded archive contains per-step trajectories and simulation summaries but no OGR field or formula. The exact OGR values in the screenshot therefore cannot be independently recalculated from the project without the external spreadsheet/formula. If OGR is a deterministic metric calculated solely from trajectories, it should match between CutDFS and Edge whenever the corrected Edge fallback remains inactive, because their complete trajectories are then identical.
