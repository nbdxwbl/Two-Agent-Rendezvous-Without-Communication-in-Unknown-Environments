# Dual-Agent Rendezvous in Unknown Environments

A grid-based simulator for two agents that rendezvous using independent local observations and private exploration histories, without communication.

## Algorithms

| Config name | Policy | Direction / configuration |
|---|---|---|
| `dfs` | Original left/right-priority depth-first search | `handedness`, `initial_heading` |
| `short_dfs` | DFS with shortest-path return to pending branches and known frontiers | `handedness`, `initial_heading` |
| `cut_dfs` | `short_dfs` + strict enclosed-region pruning + shortest known-map evacuation | `handedness`, `initial_heading` |
| `corner` | Final corner policy: enhanced pending-branch return plus private-map bottom-right fallback | `handedness`, `initial_heading` |
| `bfs` | Left/right-priority breadth-first exploration | `handedness`, `initial_heading` |
| `greedy` | Greedy nearest-frontier search | `handedness`, `initial_heading` |
| `god` | Full-information centralized BFS oracle | Both agents must use it |
| `random` | Random walk | — |
| `demo` | Fixed-action test policy | `action` required |
| `wait` | Stationary policy | — |

Left/right result labels use uppercase suffixes, e.g. `dfs_L__dfs_R`. Result folders also separate A/B initial-heading pairs.

## Run

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/corner_dual_left_right.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

Single-run profiles are in `configs/experiments/`; batch profiles are in `configs/batches/`. The complete field reference and the consolidated algorithm descriptions are in [`configs/README_CONFIG_CN.md`](configs/README_CONFIG_CN.md).

## Information and movement model

- Each agent receives only its own five-cell cross observation and private history. Agents do not exchange position, map, trajectory, search stack, pruning state, or plans.
- The environment is unknown to the policies. Any BFS route used by `short_dfs`, `cut_dfs`, or `corner` is computed only on that agent's already-known traversable cells.
- Movement is four-neighbor. Rendezvous includes same-cell, orthogonal-neighbor, and unoccluded diagonal pairs; both orthogonal side cells must be traversable for diagonal success.
- `cut_dfs` combines shortest-backtracking DFS and strict enclosed-region pruning. When a reachable unpruned exit exists, it reserves a shortest route on the agent's known map before newly enclosed cells are masked from planning.
- `corner` uses the enhanced global pending-branch return behavior. When its exploration phase first returns `WAIT`, it navigates to the bottommost, then rightmost, reachable `FREE` cell in its own known map and waits there. This is not the true map's global bottom-right corner.
- `god` reads the complete map and is an oracle upper-bound reference, not a no-communication policy.

## Results

`results/experiments/<algorithm_pair>/<heading_pair>/<map>/<experiment>/<run_id>/` stores each run independently. Batch CSV summaries are written to `results/batch_summaries/`.
