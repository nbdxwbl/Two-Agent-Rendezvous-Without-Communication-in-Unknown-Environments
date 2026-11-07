# Dual-Agent Rendezvous in Unknown Environments

A grid-based simulator for two agents that must rendezvous using independent local observations and no communication.

## Algorithms

| Config name | Policy | Direction |
|---|---|---|
| `dfs` | Original left/right-priority DFS | `handedness` |
| `bfs` | Left/right-priority BFS | `handedness` |
| `greedy` | Greedy frontier search | `handedness` |
| `short_dfs` | Scheme-C shortest-backtracking DFS | `handedness` |
| `cut_dfs` | Shortest-backtracking DFS with strict enclosed-region pruning | `handedness` |
| `god` | Full-information centralized BFS oracle | Both agents must use it |
| `random` | Random walk | — |
| `demo` | Fixed-action test policy | `action` required |
| `wait` | Stationary policy | — |

Left/right result labels use uppercase suffixes, e.g. `dfs_L__dfs_R`.

## Run

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

Single-run profiles are in `configs/experiments/`; batch profiles are in `configs/batches/`. Restore the separately stored `maps/` package and benchmark maps before running map-backed profiles.

## Model

- Policies receive only their own five-cell cross observation and private history.
- Movement is four-neighbor. Rendezvous includes same-cell, orthogonal-neighbor, and unoccluded diagonal pairs; both orthogonal side cells must be traversable for diagonal success.
- `cut_dfs` treats known obstacles and the agent's own trajectory as virtual barriers. Enclosed components are strictly pruned; the trajectory boundary remains traversable.
- `god` reads the complete map and is an oracle upper bound, not a no-communication policy.

## Results

`results/experiments/<algorithm_pair>/<map>/<experiment>/<run_id>/` stores each run independently. Batch CSV summaries are written to `results/batch_summaries/`.
