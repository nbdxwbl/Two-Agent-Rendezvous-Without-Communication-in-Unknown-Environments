# 批量实验配置说明

批量实验管理器通过一个 JSON 配置展开参数组合。它不修改算法，不复制地图，也不创建断点续跑文件。

## 参数组织

- `base_config`：单次实验基础配置。未被批量项覆盖的参数全部沿用这里的值。
- `maps`：地图列表。每项通过 `map` 覆盖基础配置中的地图参数。
- `algorithm_pairs`：算法组合列表。每项分别指定 A、B 的算法名称、左右优先级和初始朝向。
- `seeds`：种子列表。`start_seed` 控制初始位置采样；`algorithm_seed` 控制算法随机过程。二者可以独立设置。
- `overrides`：所有实验共同使用的参数覆盖。可以覆盖任意配置分区，例如 `scenario`、`simulation`、`visualization`、`recording`、`output`。
- 单个地图、算法组合或种子项还可以携带 `overrides`，用于对某一维度的个别实验做额外设置。

总实验数 = 地图数 × 算法组合数 × 种子数。

## 当前示例

`example_batch.json` 使用 Maps v1.1 的 9 张正式候选地图、双 DFS 组合和 3 组种子，共 27 组实验。

地图类别必须与项目中的实际目录对应：`maze`、`random`、`rooms`。地图文件应位于 `maps/benchmarks/movingai/<category>/`。

## 运行前预览

```powershell
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only
```

只显示组合，不运行实验，也不创建任何文件。

## 正式运行

```powershell
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

算法名使用短标识（dfs/bfs/greedy/short_dfs/cut_dfs/god/random/demo/wait），左右方向在结果目录中写为大写 L/R。每次批量运行只生成一份 CSV，默认位于 `results/batch_summaries/`。该 CSV 在批次开始时创建，每完成一组实验追加一行；批次结束后在同一文件内更新最终状态和结束时间。每个单次实验仍按原有规则保存在 `results/experiments/`。

## 自定义示例

- 想增加算法组合：向 `algorithm_pairs` 追加一项。
- 想增加随机种子：向 `seeds` 追加一项。
- 想更改最大步数：修改 `overrides.simulation.max_steps`，可设为 `"2n"` 或整数。
- 想固定初始位置：在 `overrides.scenario` 中同时设置 `agent_a_start` 和 `agent_b_start`。
- 想更改记录刷新频率：修改 `overrides.recording.flush_every_steps`。
- 想开启实时窗口：修改 `overrides.visualization.mode` 为 `live`；批量实验通常建议保持 `headless`。

## 运行策略

批量实验串行执行：上一组结束后再启动下一组。某一组发生异常会记录在汇总表并继续后续组合。没有断点续跑，不生成 checkpoint 文件。汇总 CSV 每组结束后追加一行，这个写入发生在单次仿真结束后，不增加每一步的仿真开销。如果进程被手动中断，已完成行仍留在同一份汇总表中，批次状态会保持 running；这种未完成汇总表不会参与自动去重。
