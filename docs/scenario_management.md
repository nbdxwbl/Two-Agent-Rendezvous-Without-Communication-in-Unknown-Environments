# 实验场景管理与检索

## 1. 场景与实验结果的区别

- **Scenario（场景）**固定地图身份、地图内容指纹、A/B 初始位置、起点随机种子及起点约束。
- **Experiment result（实验结果）**在某个 Scenario 上运行指定算法、参数和随机种子后产生，包含逐步记录、轨迹、统计摘要和动画。

一个 Scenario 可以被多个实验名称、算法组合重复使用。场景初始条件不等于一次算法运行结果。

## 2. 新统一流程中的场景命名

新入口 `examples/run_experiment.py` 不再生成 `SCN_001`、`SCN_002` 这类递增编号。它根据以下初始条件计算稳定的场景键：

- 地图来源、地图名称及地图内容指纹；
- A、B 手动起点，或起点抽样种子；
- 是否要求起点不同；
- 是否要求处于同一连通分量；
- 连通性设置。

场景文件仍保存在：

```text
configs/scenarios/<map_source>/<map_id>/
```

相同初始条件会得到相同场景键和文件路径，并覆盖更新该场景文件；条件不同则得到不同场景键。旧版 `SCN_###` 文件仍保留并可读取。

`ScenarioManager.next_scenario_id()` 仅为旧版工作流保留，新统一入口不会调用它。

## 3. 地图生成的重复检测

统一入口通过 `maps/generated_map_manager.py` 保存随机生成地图。地图文件名由地图名称和生成条件指纹决定。生成条件包括生成器、宽高、障碍率、随机种子、连通性约束、连通性类型、最少空闲格数和最大尝试次数。

- 参数完全相同：同一地图文件和元数据文件被重写。
- 参数不同：生成不同文件名，不会覆盖另一组地图。

生成地图目录：

```text
maps/generated/
```

每张生成地图同时有 `.map` 文件和描述生成参数、地图指纹的 `.json` 侧车文件。

## 4. 统一实验配置入口

编辑：

```text
configs/experiments/default_experiment.json
```

运行：

```powershell
python -m examples.run_experiment
```

配置内容包括：

- `experiment_name`：实验名称，是结果检索的主要入口；
- `map`：地图来源、地图文件或随机生成参数；
- `scenario`：起点随机种子、手动起点、起点约束；
- `algorithms`：Agent A、B 各自的算法名称及算法参数；
- `simulation`：最大步数、算法随机种子；
- `visualization`：实时播放、单步调试、无界面运行或 GIF 导出。

当前运行入口注册 `random_walk` 随机游走基线和 `scripted_demo` 固定动作测试策略。`scripted_demo` 仅用于检查配置、场景、仿真和保存流程，不是正式探索算法。BFS、DFS 和 Frontier Exploration 后续接入相同算法工厂。

## 5. 实验结果命名与覆盖规则

结果目录：

```text
results/raw/simulations/
├── experiment_index.json
├── experiment_index.csv
└── <experiment_name>/
    └── <condition_fingerprint>/
        ├── experiment_metadata.json
        ├── map_snapshot.map
        ├── steps.jsonl
        ├── trajectory.csv
        ├── summary.json
        └── animation.gif
```

实验条件指纹由地图来源和内容、起点与场景、A/B 算法及其参数、算法随机种子、最大步数和模型规则共同计算。

- 同名且条件完全一致：覆盖之前的结果目录，不新增重复记录。
- 同名但条件不同：在同一实验名称下保留不同指纹目录。
- 实验名称不同：结果分别存放，互不覆盖。

`experiment_index.csv` 适合 Excel 筛选；`experiment_index.json` 供程序读取。通过 `SimulationRunManager.find_experiments("实验名")` 可遍历该名称下的结果。若同一名称有多组条件，使用 `condition_fingerprint` 指定回放对象。

旧版 `RUN_######` 结果不会自动删除。新流程不再创建 RUN 序号；管理器保留对旧版运行记录的兼容读取。

## 6. 查找和回放

打开 `results/raw/simulations/experiment_index.csv`，按 `experiment_name` 筛选即可查看该实验名称下的所有条件组合和结果摘要。

回放时编辑 `examples/replay_simulation.py` 中的：

```python
EXPERIMENT_NAME = "demo_fixed_policy"
CONDITION_FINGERPRINT = None
```

如果该实验名只有一组条件，指纹可留空；如果有多组条件，则填入 CSV 中对应的 `condition_fingerprint`。

## 7. 删除误创建的实验结果

只删除某次实验结果时，进入：

```text
results/raw/simulations/<实验名>/<条件指纹>/
```

删除对应的条件指纹文件夹即可。随后运行一次实验管理器的 `rebuild_index()`，或重新运行任意一次实验，索引会根据磁盘内容重建。

删除该实验名称下所有结果时，删除：

```text
results/raw/simulations/<实验名>/
```

不要删除整个 `results/raw/simulations/`，除非确实希望清空所有实验结果。地图文件和 Scenario 文件是独立保存的，删除实验结果不会删除它们。
