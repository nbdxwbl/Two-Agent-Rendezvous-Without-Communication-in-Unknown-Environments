# Single-run experiment profiles

Run a profile from the project root:

```bash
python -m examples.run_experiment --config configs/experiments/<profile>.json
```

Each profile defines the map, reusable A/B scenario, two independent policies, step limit, visualization, recording interval, and result root. `map.source` supports `movingai`, `simple_test`, and `generated`. `simulation.max_steps` accepts `"2n"` or a non-negative integer; `algorithm_seed` is used for A and the next integer seed for B.

Supported policies:

- `dfs` / `dfs_left` / `dfs_right`: left/right-priority DFS.
- `bfs` / `bfs_left` / `bfs_right`: left/right-priority BFS.
- `greedy_frontier`: nearest reachable known frontier.
- `dfs_shortest_backtracking` (aliases: `dfs_shortest`, `dfs_shortest_left`, `dfs_shortest_right`): Scheme-C shortest-backtracking DFS.
- `random_walk`: random known-free neighbor selection.
- `scripted_demo`: fixed-action pipeline test.
- `god_bfs`: full-map paired oracle; both agents must use it and it is not an unknown-environment policy.

DFS/BFS/frontier policies accept `handedness` (`left` or `right`) and `initial_heading` (`up`, `right`, `down`, `left`). Keep map, scenario, step limit, and seeds fixed when comparing policies.

The `maps/` package and benchmark data are not included in this source archive. Restore them before running profiles.
