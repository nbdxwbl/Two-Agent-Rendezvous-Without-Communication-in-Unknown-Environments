# 项目代码更新说明

本压缩包包含项目源码、配置、测试和文档，不包含体积较大的 `maps/` 地图包、地图数据、实验结果、虚拟环境或 IDE 缓存。

## 合并方式

1. 先备份当前项目。
2. 将压缩包解压到项目根目录，保留目录结构并允许更新同名源码和文档。
3. 将原项目的 `maps/` 目录及地图数据放回根目录；不要用空目录替代。
4. 保留已有 `results/` 实验结果和 `configs/scenarios/` 场景记录。
5. 安装 `requirements.txt` 中的依赖后，再运行测试和实验。

## 新增算法

- `greedy_frontier`：最近可达已知前沿点搜索。
- `dfs_shortest_backtracking`：方案 C 最短回溯左右优先 DFS；也支持 `dfs_shortest`、`dfs_shortest_left`、`dfs_shortest_right` 别名。

示例配置：

```bash
python -m examples.run_experiment --config configs/experiments/greedy_frontier_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
```

## 测试

```bash
python -m pytest -q
```

完整测试依赖项目原有 `maps/` 包及相应测试地图。当前交付包未包含它们。
