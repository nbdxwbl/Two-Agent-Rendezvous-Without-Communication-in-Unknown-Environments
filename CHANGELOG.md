# Changelog

## 2026-11-07 — Rendezvous, pruning, and short algorithm labels

- Added clear-diagonal rendezvous: diagonal endpoints succeed only when both orthogonal side cells are traversable.
- Added `cut_dfs`: Scheme-C shortest-backtracking DFS with strict private-map pruning of enclosed components formed by known obstacles and the agent's own trajectory; the trajectory boundary remains traversable.
- Added `wait` as a stationary policy and normalized algorithm identifiers to `dfs`, `bfs`, `greedy`, `short_dfs`, `cut_dfs`, `god`, `random`, `demo`, and `wait`.
- Standardized result labels with uppercase left/right suffixes, e.g. `dfs_L__dfs_R`.
- Canonicalized names in config snapshots, metadata, result indexes, and batch CSVs; legacy verbose names remain accepted as input aliases.
- Persisted final runtime policy diagnostics and added cut-DFS pruning counters to batch summaries.

## 2026-11-06 — Frontier policies and documentation

- Added `greedy`: nearest reachable known-frontier exploration.
- Added `short_dfs`: left/right-priority DFS with Scheme-C shortest-path backtracking and frontier fallback.
- Added known-map BFS tree, path reconstruction, and frontier helpers.
- Kept the original `dfs` parent-stack behavior unchanged.
- Rewrote the project README and updated algorithm, architecture, and configuration guides.

## 2026-11-04 — GOD BFS Oracle

- Added centralized two-agent full-map BFS rendezvous planner.
- The oracle now shares the simulator's same-cell, orthogonal, and clear-diagonal rendezvous rules.
- This oracle uses full-map information and is an upper-bound reference, not an unknown-environment/no-communication policy.
