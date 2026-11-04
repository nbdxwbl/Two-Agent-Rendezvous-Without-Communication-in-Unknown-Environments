# 项目使用说明

## 一、安装和运行

在项目根目录执行以下命令：

```bash
python -m pip install -r requirements.txt
python -m examples.run_experiment
```

使用其他实验配置：

```bash
python -m examples.run_experiment --config configs/experiments/bfs_dual_left_right.json
```

PyCharm 中将 Working Directory 设置为项目根目录，模块选择 `examples.run_experiment`。 `python -m` 后面应该填模块名，不是 `.py` 文件名。

## 二、各 Part 作用

| Directory | Purpose |
|---|---|
| `algorithms/` | BFS、DFS、Random Walk 等智能体搜索策略。 |
| `simulation/` | 代理私有记忆、局部观测、同步移动、汇合判定和记录。 |
| `experiments/` | 实验配置校验、场景管理、结果目录和索引管理。 |
| `tools/` | 独立维护工具，例如实验结果去重；不参与仿真主流程。 |
| `configs/experiments/` | 实验 JSON 配置文件。 |
| `configs/scenarios/` | 可复用的初始场景和场景索引。 |
| `visualization/` | 地图静态预览和实时调试显示。 |
| `examples/` | 实验主入口和场景查询工具。 |
| `tests/` | 自动化测试。 |
| `docs/` | 模型假设、算法说明、架构、优化验证和实验去重规则。 |
| `results/experiments/` | 自动生成的实验结果，按算法、地图、实验组和 run 分层存储。 |

## 三、实验参数

请从 `configs/experiments/default_experiment.json` 复制出新的实验配置，再修改以下区块：

- `map`: 选择 MovingAI 地图、简单测试地图或随机生成地图。
- `scenario`: 设置双智能体初始位置、随机种子和是否要汇合连通分量。
- `algorithms`: 分别设置 Agent A 和 Agent B 的算法、左右优先级和初始朝向。
- `simulation`: 设置最大步数和算法随机种子。 `2n` 表示共同连通自由区域大小的两倍。
- `visualization`: 正式实验使用 `headless`，`live` 和 `step` 仅用于调试。
- `recording`: 设置 JSONL/CSV 定期刷新间隔。
- `output`: 设置实验结果根目录。

JSON 格式不支持行内注释，更完整的参数解释请参阅 `configs/experiments/README_CN.md`。

## 四、结果目录

新的实验结果默认写入 `results/experiments/`。每次实验都会创建独立的 run ID，不会覆盖旧结果。根目录下有 `experiment_index.csv` 和 `experiment_index.json`，用于后续检索和对比。

每个 run 保留 `map_snapshot.map`、`steps.jsonl`、`trajectory.csv`、`experiment_metadata.json` 和 `summary.json`，可直接导入独立的 DualAgentViewer 查看。

## 五、地图文件提醒

本次仅整理了核心代码，没有包含原项目的 `maps/` 目录和基准地图数据。运行前必须将原项目的 `maps/` 完整放回项目根目录，不要使用其他版本替换。

## 六、实验结果去重

去重与仿真运行完全分离，不会增加每次实验的扫描开销。

```bash
# 预览，不删除
python -m tools.deduplicate_results

# 确认后删除重复文件夹并更新 CSV/JSON 索引
python -m tools.deduplicate_results --apply

# 手动删除文件夹后重建索引
python -m tools.deduplicate_results --verify
```

只有种子明确、实验已完成、条件指纹一致且轨迹和结果也一致的 Run 才会被去重。种子为 `null` 或相同条件产生不同轨迹时会保留并报告。默认预览不生成报告；成功执行清理后才生成并覆盖 `deduplication_report.csv`。如需保存单次预览报告，可使用 `--report 自定义路径.csv`。详细规则见 `docs/experiment_deduplication.md`。

报告文件策略：普通预览不生成报告；只有 `--apply` 实际完成清理后才生成固定名称 `deduplication_report.csv`，下一次成功清理会覆盖它。需要归档某次预览时，显式指定 `--report <路径>`。旧版已生成的带时间戳报告不会自动删除，可按 `docs/deduplication_report_policy.md` 中的 PowerShell 命令一次性清理。


## 结果目录说明

新版实验入口默认将结果写入 `results/experiments/`。旧版 `results/raw/simulations/` 已停止使用；如果该目录仍存在，通常是旧代码/旧配置运行留下的历史目录，不会由新版默认入口继续写入。确认不再需要后可手动删除。
