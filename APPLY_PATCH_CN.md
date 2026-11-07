# 项目更新说明

本更新包包含算法、仿真规则、配置、测试和文档；不包含较大的 `maps/` 地图包、地图数据、实验结果、虚拟环境或 IDE 缓存。

## 合并

1. 先备份现有项目。
2. 解压到项目根目录，保留目录结构并更新同名文件。
3. 将原项目 `maps/` 包和地图数据放回根目录。
4. 保留现有场景记录；旧 `results/` 可由研究者自行归档或删除。新运行使用新的算法目录名。
5. 安装 `requirements.txt` 后运行 `python -m pytest -q`。

## 新增与调整

- `cut_dfs`：方案 C 最短回溯 DFS + 严格封闭区域剪枝。
- 斜对角无遮挡汇合：两侧正交格均可通行才成功。
- 新算法短名称：`dfs`、`bfs`、`greedy`、`short_dfs`、`cut_dfs`、`god`、`random`、`demo`、`wait`。
- 左右优先结果目录使用大写后缀，如 `short_dfs_L__short_dfs_R`。旧长名称仍可作为配置输入，但新结果统一写入短名称。

## 示例

```bash
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
```

完整地图加载和全量测试依赖未随包提供的 `maps/` 源码及地图数据。
