# Dual-Agent Rendezvous in Unknown Environments

A grid-based simulator for two agents that rendezvous using independent local observations and private exploration histories, without communication.

## Algorithms

| Config name | Policy | Direction / configuration |
|---|---|---|
| `dfs` | Original left/right-priority depth-first search | `handedness`, `initial_heading` |
| `short_dfs` | DFS with shortest-path return to pending branches and known frontiers | `handedness`, `initial_heading` |
| `cut_dfs` | `short_dfs` + strict enclosed-region pruning + shortest known-map evacuation | `handedness`, `initial_heading` |
| `edge` | `cut_dfs` + BFS approach to the flood-derived outer-face walk + hand-following fallback | `handedness`, `initial_heading` |
| `explore_edge` | `edge` + open-space straight continuation + explored-area boundary following | `handedness`, `initial_heading` |
| `away` | `explore_edge` + compare explored half-planes only when a front wall blocks forward motion; otherwise no physical wall-following and continue straight when legal | `handedness`, `initial_heading` |
| `bfs` | Left/right-priority breadth-first exploration | `handedness`, `initial_heading` |
| `greedy` | Greedy nearest-frontier search | `handedness`, `initial_heading` |
| `info` | Information-gain-per-cost frontier search; scores the number of adjacent UNKNOWN cells against known-map travel distance, then falls back to remaining unvisited known-free cells | `handedness`, `initial_heading` |
| `lat` | Bounded beam search over short frontier sequences; minimizes predicted first-arrival latency of candidate frontiers | `handedness`, `initial_heading`; optional `lookahead`, `beam_width`, `candidate_limit` |
| `god` | Full-information centralized BFS oracle | Both agents must use it |
| `random` | Random walk | — |
| `demo` | Fixed-action test policy | `action` required |
| `wait` | Stationary policy | — |

Left/right result labels use uppercase suffixes, e.g. `edge_L__edge_R`. Result folders also separate A/B initial-heading pairs.

## Run

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/edge_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/explore_edge_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/away_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/greedy_L_vs_wait.json
python -m examples.run_experiment --config configs/experiments/info_L_vs_wait.json
python -m examples.run_experiment --config configs/experiments/lat_L_vs_wait.json
python -m tools.batch_experiment_manager --config configs/batches/waiting_for_mom_frontier_comparison.json
python -m examples.run_experiment --config configs/experiments/away_random_medium_48_seed2026.json
python -m examples.run_experiment --config configs/experiments/explore_edge_random_low_32_seed2028.json
python -m examples.run_experiment --config configs/experiments/explore_edge_random_low_32_seed2026.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

Single-run profiles are in `configs/experiments/`; batch profiles are in `configs/batches/`. The complete field reference and consolidated algorithm descriptions are in [`configs/README_CONFIG_CN.md`](configs/README_CONFIG_CN.md). The Edge rename and perimeter fallback are documented in [`docs/edge_refactor_validation.md`](docs/edge_refactor_validation.md); the CutDFS/Edge backtracking-parity correction is recorded in [`docs/edge_backtracking_parity_correction.md`](docs/edge_backtracking_parity_correction.md).

## Information and movement model

- Each agent receives only its own five-cell cross observation and private history. Agents do not exchange position, map, trajectory, search stack, pruning state, or plans. Cell states are UNKNOWN, FREE and OBSTACLE only; sensed map limits are ordinary OBSTACLE cells.
- The environment is unknown to the policies. BFS routes used by `short_dfs`, `cut_dfs`, `edge`, and `explore_edge` are computed only on that agent's already-known traversable cells.
- Movement is four-neighbor. Rendezvous includes same-cell, orthogonal-neighbor, and unoccluded diagonal pairs; both orthogonal side cells must be traversable for diagonal success.
- `cut_dfs` prunes zero-liberty regions enclosed by cumulative observed FREE cells and walls, using one exterior flood. Trajectory loops are not a separate rule. Known-FREE pruned cells remain traversable for BFS.
- `edge` inherits CutDFS exploration unchanged. On completion, exterior flood fill of the private known-FREE graph identifies an outer-face walk; walls and unknown space admit water in this perimeter flood. BFS approaches the nearest walk cell, then the agent circulates according to handedness. No boundary marker, true-map dimensions or peer state is used.
- `explore_edge` is a separate subclass of `edge`. It preserves the two local exploration rules: continue straight through open space while the forward cell is known FREE and outside the previously explored footprint; when the forward cell meets the previous known-FREE footprint, follow that footprint's spatial boundary rather than the ordered movement trajectory. Stale boundary-following state is cleared when neither forward nor configured hand-side contact remains. No information-gain ranking is used. Once the base exploration returns `WAIT`, it inherits `edge`'s perimeter fallback. All known walls in its eight-neighborhood end open-space cruising, with no special map-limit exception.
- Opposite hands traverse a common closed outer-face walk in reverse directions, including repeated cells at narrow branches. The rendezvous guarantee requires both agents to enter the same outer walk.
- `god` reads the complete map and is an oracle upper-bound reference, not a no-communication policy.

## Results

`results/experiments/<algorithm_pair>/<heading_pair>/<map>/<experiment>/<run_id>/` stores each run independently. Batch CSV summaries are written to `results/batch_summaries/`.
