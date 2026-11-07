# Changelog

## 2026-11-06 — Frontier policies and documentation

- Added `greedy_frontier`: nearest reachable known-frontier exploration.
- Added `dfs_shortest_backtracking`: left/right-priority DFS with Scheme-C shortest-path backtracking and frontier fallback.
- Added known-map BFS tree, path reconstruction, and frontier helpers.
- Kept the original `dfs` parent-stack behavior unchanged.
- Registered the new policies and added dual-agent example profiles and focused tests.
- Rewrote the project README and updated algorithm, architecture, and configuration guides.
- Added a maintenance audit; no project source files were deleted.

## 2026-11-04 — GOD BFS Oracle

- Added centralized two-agent full-map BFS rendezvous planner.
- Optimizes synchronous rendezvous time under the same-cell-or-adjacent success rule.
- Added paired-policy registration, config validation, example profile, and tests.
- This oracle uses full-map information and is an upper-bound reference, not an unknown-environment/no-communication policy.
