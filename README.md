# Dual-Agent Unknown-Environment Rendezvous Simulation

A synchronous grid-world simulator for two agents exploring independently and attempting to rendezvous. Each agent receives only its own five-cell local observation and private map. Agents do not communicate or access the peer's state.

## Model

- Four-neighbor movement; one joint action per simulation step.
- Local observation: current cell plus its four orthogonal neighbors.
- Unknown cells cannot be entered until observed as free.
- Rendezvous succeeds in the same cell or in orthogonally adjacent cells.

## Policies

| Config name | Policy | Summary |
|---|---|---|
| `dfs` | Left/right-priority DFS | Explicit DFS stack; L-F-R or R-F-L branch order and parent-edge backtracking |
| `bfs` | Left/right-priority BFS | FIFO exploration with shortest navigation over the private known map |
| `greedy_frontier` | Greedy frontier search | Navigate to the nearest reachable known frontier |
| `dfs_shortest_backtracking` | Shortest-backtracking DFS | Preserve DFS order; shortest-path return to pending stack branches, then nearest-frontier fallback |
| `random_walk` | Random walk | Randomly choose among known-free neighbors |
| `god_bfs` | Full-map oracle | Centralized full-map upper bound; not an unknown-environment/no-communication policy |
| `scripted_demo` | Fixed-action test policy | Pipeline testing only |

DFS/BFS and both frontier policies accept `handedness` (`left`/`right`) and `initial_heading` (`up`/`right`/`down`/`left`). Shortest-backtracking DFS also accepts `dfs_shortest`, `dfs_shortest_left`, and `dfs_shortest_right` aliases.

## Run

```bash
pip install -r requirements.txt
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
```

The `maps/` package and map datasets are intentionally not included in this source archive. Restore the project's original `maps/` directory at the repository root before loading benchmark maps, generating maps, or running the full test suite.

New policy examples:

```bash
python -m examples.run_experiment --config configs/experiments/greedy_frontier_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
```

Batch runs:

```bash
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

## Project layout

- `algorithms/`: policy implementations and shared search helpers.
- `simulation/`: private observations, agents, synchronous transitions, rendezvous checks and recording.
- `experiments/`: experiment configuration, scenarios and run indexing.
- `configs/`: single-run profiles, batch profiles and reusable scenarios.
- `maps/`: external map package and datasets; not bundled here.
- `tests/`: unit and regression tests.
- `docs/`: model, architecture, algorithm and maintenance notes.

Runs are stored under `results/experiments/<algorithm-pair>/<map-id>/<experiment-name>/<run-id>/`. Each run keeps its config and map snapshots, `steps.jsonl`, `trajectory.csv`, `summary.json`, and metadata. Existing runs are not overwritten.

See `README_CN.md` for the Chinese guide, `configs/README_CONFIG_CN.md` for configuration, and `docs/redundancy_audit.md` before removing project files.
