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

`results/experiments/<algorithm_pair>/<heading_pair>/<map>/<experiment>/<run_id>/` stores each run independently, separating A/B initial-heading combinations. Batch CSV summaries are written to `results/batch_summaries/` with filenames generated from the expanded experiment parameters.

- `cut_short_dfs_L / cut_short_dfs_R`: strict enclosed-region pruning with shortest known-map evacuation, followed by shortest-backtracking DFS.

## Corner

新增 `corner` 策略、单次配置 `configs/experiments/corner_dual_left_right.json` 和批次配置 `configs/batches/corner_comparison.json`。行为、运行命令和结果目录见 `configs/README_CONFIG_CN.md` 的 Corner 章节。

新增 `corner_pro`、批量参数自动命名和可选精简结果。详见 configs/README_CONFIG_CN.md 的 corner_pro 章节。

## chat 与 corner_pro 正式命名

`conner_pro` 更正为 `corner_pro`，旧名称仍可输入。新增 `chat`：最多256轮快速探索，之后认证完整私有地图并汇向共同右下角；不读取对方信息。理论条件、配置、171项测试与471次实验的完整结果见 `docs/chat.md`。当前有限预算实验尚未全面优于corner_pro。

运行：`python -m examples.run_experiment --config configs/experiments/chat_dual.json`；轻量批次：`python -m tools.batch_experiment_manager --config configs/batches/chat_comparison.json`。
