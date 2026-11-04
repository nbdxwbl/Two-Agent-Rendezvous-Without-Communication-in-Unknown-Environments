# 实验结果去重工具

`tools/deduplicate_results.py` 是独立的维护脚本，不会在仿真运行过程中执行。默认使用现有 `experiment_index.json` 定位指纹重复的候选实验，只检查这些候选文件夹，不会递归遍历所有历史结果。

## 1. 基本用法

在项目根目录的 PyCharm 终端执行：

```bash
# 先预览，不删除任何文件夹
python -m tools.deduplicate_results

# 交互确认后删除重复文件夹并更新索引
python -m tools.deduplicate_results --apply

# 非交互方式，跳过确认（请谨慎）
python -m tools.deduplicate_results --apply --yes

# 手动删除结果后，从磁盘实际文件重建索引
python -m tools.deduplicate_results --verify
```

也可以通过 `--root` 指定其他结果根目录。

## 2. 判定规则

- 优先按 `condition_fingerprint` 分组，并重新校验元数据中的完整条件。
- 算法种子、A 种子和 B 种子都必须有明确值；只要任一种子为 `null`，就跳过自动删除。
- 只处理已结束的实验；`running` 和 `interrupted` 不参与删除。
- 比较 `map_snapshot.map`、`steps.jsonl`、`trajectory.csv` 文件摘要，以及不含运行耗时和时间戳的稳定结果摘要。
- 只有实验条件和实际轨迹都一致的运行才会去重。相同条件但输出不同时，保留不同结果并报告冲突。
- 完全相同的多份结果中，保留最早完成的那份。

## 3. 索引和审计报告

- 默认预览不会创建报告文件，只在终端显示候选删除清单。
- 真正执行 `--apply` 并完成清理后，才生成 `deduplication_report.csv`。
- 默认报告采用固定文件名；下一次成功清理会覆盖上一份报告，不会不断累积带时间戳的报告。
- 如需保存某次预览或归档某次清理记录，可显式指定 `--report path/to/report.csv`。
- 没有可删除内容时，不生成默认报告。

`--apply` 删除重复文件夹后，直接基于已读取的索引更新 `experiment_index.json` 和 `experiment_index.csv`，不需要重新扫描所有保留的文件夹。

## 4. 安全注意

1. 先预览，再检查报告中的待删除 Run ID。
2. 执行 `--apply` 前停止所有正在运行的实验；索引中存在 `running` 时工具会拒绝删除。
3. `--apply` 会永久删除重复 Run 文件夹，请先确认备份。
4. 手动删除结果文件夹后，用 `--verify` 根据磁盘实际文件重建索引。
5. 只有 `--verify` 会递归扫描结果文件夹；普通预览只检查指纹重复的候选文件夹。

## 5. 对仿真程序的影响

该工具不会被 `examples.run_experiment` 导入或调用，不会改变算法、模拟步进、汇合判定或 DualAgentViewer 的文件格式。
