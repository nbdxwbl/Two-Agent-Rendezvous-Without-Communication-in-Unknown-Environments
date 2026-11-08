# 未知环境无通信双智能体汇合仿真

基于二维四邻域栅格地图，研究两个智能体仅依靠各自局部观测、无通信条件下的汇合策略。

## 算法

| 配置名 | 算法 | 方向参数 |
|---|---|---|
| `dfs` | 原始左右优先 DFS | `handedness` |
| `bfs` | 左右优先 BFS | `handedness` |
| `greedy` | 贪心前沿搜索 | `handedness` |
| `short_dfs` | 最短回溯左右优先 DFS（方案 C） | `handedness` |
| `cut_short_dfs` | 封闭区域剪枝 + 最短出口撤离 + 最短回溯 DFS | `handedness` |
| `cut_dfs` | 最短回溯 DFS + 严格封闭区域剪枝 | `handedness` |
| `god` | 全知集中式 BFS 上界 | 无；A/B 必须同时使用 |
| `random` | 随机游走 | 无 |
| `demo` | 固定动作测试策略 | 必填 `action` |
| `wait` | 原地等待 | 无 |

左右优先结果目录使用大写后缀，例如 `dfs_L__dfs_R`。其他算法不添加方向后缀。

## 运行

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

单次实验配置位于 `configs/experiments/`，批量实验配置位于 `configs/batches/`。本交付包包含 `maps/` 源码和基准地图数据。

## 关键规则

- 每个策略只接收自己的五格局部观测和私有历史，不读取真实地图或对方状态。
- 移动仅允许上下左右；汇合包括同格、正交相邻，以及无遮挡斜对角（两个正交侧格均可通行）。
- `cut_dfs` 将已知物理障碍与自身轨迹作为虚拟边界，通过洪水填充识别封闭区域；内部区域严格剪枝，轨迹边界保留可通行。
- `god` 使用完整地图，仅作为全知上界，不属于未知环境无通信策略。

## 结果

新结果保存在 `results/experiments/<算法对>/<A_B初始朝向>/<地图>/<实验名>/<run_id>/`。例如 `dfs_R__dfs_L/up_down/` 表示 A 初始朝向向上、B 初始朝向向下。每次运行独立保存 metadata、配置快照、地图快照、逐步记录、轨迹和汇总。批量 CSV 汇总位于 `results/batch_summaries/`，文件名根据展开后的实验参数自动生成。

`cut_short_dfs` 是独立新增算法，不覆盖 `cut_dfs`。

## Corner

新增 `corner` 策略、单次配置 `configs/experiments/corner_dual_left_right.json` 和批次配置 `configs/batches/corner_comparison.json`。行为、运行命令和结果目录见 `configs/README_CONFIG_CN.md` 的 Corner 章节。

新增 `corner_pro`、批量参数自动命名和可选精简结果。详见 configs/README_CONFIG_CN.md 的 corner_pro 章节。

## chat 与 corner_pro 正式命名

`conner_pro` 更正为 `corner_pro`，旧名称仍可输入。新增 `chat`：最多256轮快速探索，之后认证完整私有地图并汇向共同右下角；不读取对方信息。理论条件、配置、171项测试与471次实验的完整结果见 `docs/chat.md`。当前有限预算实验尚未全面优于corner_pro。

运行：`python -m examples.run_experiment --config configs/experiments/chat_dual.json`；轻量批次：`python -m tools.batch_experiment_manager --config configs/batches/chat_comparison.json`。
