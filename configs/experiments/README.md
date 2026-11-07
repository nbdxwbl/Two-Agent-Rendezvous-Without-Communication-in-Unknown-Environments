# Single-run profiles

Run from the project root:

```bash
python -m examples.run_experiment --config configs/experiments/<profile>.json
```

Each profile defines a map, A/B start scenario, two policies, step limit, recording, visualization, and output root.

## Policy names

| `name` | Purpose | Parameters |
|---|---|---|
| `dfs` | Original left/right DFS | `handedness`, `initial_heading` |
| `bfs` | Left/right BFS | `handedness`, `initial_heading` |
| `greedy` | Nearest reachable known frontier | `handedness`, `initial_heading` |
| `short_dfs` | Scheme-C shortest-backtracking DFS | `handedness`, `initial_heading` |
| `cut_dfs` | `short_dfs` plus strict enclosed-region pruning | `handedness`, `initial_heading` |
| `god` | Full-map paired oracle; both agents required | — |
| `random` | Uniform random known-free neighbor | — |
| `demo` | Fixed test action | `action` |
| `wait` | Always wait | — |

`handedness` is `left` or `right`; `initial_heading` is `up`, `right`, `down`, or `left`. Legacy verbose names remain accepted but are normalized to the short names in new metadata and result directories.

## Result labels

Policies with `handedness` use uppercase suffixes: `dfs_L__dfs_R`, `cut_dfs_L__cut_dfs_R`. Other policies use their short name without a suffix.

## Profiles

- `dfs_dual_left_right.json`
- `bfs_dual_left_right.json`
- `greedy_frontier_dual_left_right.json`
- `dfs_shortest_backtracking_dual_left_right.json`
- `cut_dfs_dual_left_right.json`
- `dfs_L_vs_wait.json`
- `god_bfs_oracle.json`

The archive does not include `maps/` or benchmark map data; restore them before running these profiles.
