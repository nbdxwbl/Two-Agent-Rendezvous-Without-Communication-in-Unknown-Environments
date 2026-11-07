# Batch 1 Implementation Status

## Completed in Batch 1

- Added `GreedyFrontierExplorationPolicy` (`greedy_frontier`).
- Added `ShortestBacktrackingDFS` (`dfs_shortest_backtracking`), supporting left/right priority.
- Added known-map BFS tree, path reconstruction, and frontier detection helpers.
- Refactored the original DFS backtracking point into an overridable hook; original DFS behavior remains parent-stack backtracking.
- Registered the new policies in the experiment factory and config validator.
- Added two dual-agent example profiles and focused tests.

## Validation

- New algorithm tests: 9 passed.
- Existing DFS/BFS targeted regression tests: 7 passed.
- Experiment config/profile tests: 3 passed.
- Replayed the saved `maze_corridor2_48` map snapshot through the project `Simulator` with the same starts and 2n limit:
  - Original left/right DFS: timeout at 2822 steps, final distance 25.
  - Greedy frontier left/right: adjacent rendezvous at 700 steps.
  - Shortest-backtracking DFS left/right: adjacent rendezvous at 556 steps.
- These are single-scenario observations, not a multi-seed performance conclusion.

## Validation limitation

The uploaded project archive omitted the `maps/` source package and benchmark maps. The complete pytest suite and real map-loading pipeline therefore cannot be run from this upload alone. Algorithm-focused tests used temporary import shims; the replay used the map snapshot stored in the supplied seed2028 result archive. No shim files are included in the project.

## Follow-up

Batch 2 documentation, configuration-guide updates, redundancy audit, and final packaging are recorded in `BATCH2_COMPLETION_STATUS.md` and `docs/redundancy_audit.md`.
