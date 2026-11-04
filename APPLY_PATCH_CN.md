# 批量实验管理器补丁安装说明

本压缩包是**增量补丁**，不是完整项目。它只包含新增/需要替换的工具、一个批量配置示例、测试和说明；不包含 `algorithms/`、`maps/`、`simulation/`、`.venv/` 或其他核心项目目录，避免覆盖用户现有代码。

## 解压位置

将压缩包内容合并到当前项目根目录，保留目录结构。需要新增：

- `tools/batch_experiment_manager.py`
- `configs/batches/example_batch.json`
- `configs/batches/README_CN.md`
- `docs/batch_experiment_manager.md`

需要替换：

- `tools/deduplicate_results.py`（增加 `--summaries` 模式；原有实验结果去重功能保留）

## 使用前检查

1. 确认项目根目录已有 `examples/run_experiment.py`、`experiments/experiment_config.py` 和 `tools/deduplicate_results.py`。
2. 确认 Maps v1.1 的 9 张地图已经放到 `maps/benchmarks/movingai/maze|random|rooms/`。
3. 确认 `configs/experiments/default_experiment.json` 可正常运行单次实验。
4. 首先运行 `--list-only`，确认地图、算法和种子组合数量正确。

## 运行

```powershell
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

汇总表默认放在 `results/batch_summaries/`；单次实验仍放在 `results/experiments/`。同一份 CSV 在每组实验结束后追加一行，不额外创建 checkpoint。

## 去重汇总表

```powershell
python -m tools.deduplicate_results --summaries
python -m tools.deduplicate_results --summaries --apply
```

先预览，再执行删除。只有参数指纹和稳定结果都相同的已完成汇总表才会删除；参数相同但结果不同的汇总表全部保留。
