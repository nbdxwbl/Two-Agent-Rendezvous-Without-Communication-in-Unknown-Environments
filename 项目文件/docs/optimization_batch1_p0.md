# 第一批优化：基础环境与测试体系（2026-11-23）

## 本批范围

本批只处理 P0 基础问题，不改动 DFS、CutDFS、Edge、ExploreEdge 的决策规则、路径选择、剪枝定义或汇合判定。Away 已被项目负责人确认废案，本轮及后续性能优化均不以 Away 为目标；为避免影响公共继承链，本批也不修改 `away.py`。

## 修改内容

### 1. 分离 NumPy、SciPy、Numba 的可选导入

`algorithms/edge.py` 和 `algorithms/cut_dfs.py` 原先将 NumPy 与 SciPy 放在同一个 `try/except ImportError` 中。SciPy 缺失时会连带把已经安装的 NumPy 设为 `None`，使 Edge/CutDFS 无法使用 NumPy 栅格与 Numba 路径。

现已将三种依赖分别导入：

- NumPy 独立判断；
- SciPy 独立判断，缺失时只关闭 SciPy 专用连通/形态学辅助；
- Numba 独立判断，保留已有 JIT 或纯 Python 后备。

没有将 SciPy 加入必需依赖，避免破坏项目现有的可选依赖设计。

### 2. 修复 pytest 根目录导入与地图测试收集

新增根目录 `pytest.ini`：

```ini
[pytest]
pythonpath = .
testpaths = tests maps/tests
```

修复此前直接运行 `pytest` 时 `maps/tests/` 下测试无法导入顶层 `maps` 包的问题，并明确纳入主测试和地图测试目录。

### 3. 新增依赖隔离回归测试

新增 `tests/test_optional_dependency_imports.py`。测试在独立 Python 子进程中模拟 SciPy 不可导入，验证：

- Edge 和 CutDFS 仍能导入 NumPy；
- SciPy 专用符号正确回退为 `None`；
- Numba 已安装时仍保持可用；
- SciPy 缺失不会意外关闭 NumPy/Numba 加速路径。

## 测试结果

| 测试 | 结果 |
|---|---:|
| pytest 全量收集 | 543 项成功收集，无收集错误 |
| 依赖隔离 + Edge Numba + CutDFS Numba/增量 + 地图测试 | 27 passed |
| 核心 Edge/CutDFS/Simulator 回归组合（排除已知过期的旧轨迹断言） | 111 passed, 1 deselected |
| 当前完整测试集 | 317 passed, 226 failed |

完整测试集的 226 个失败主要来自项目中已过期的测试契约，而不是本批修改涉及的依赖导入或 pytest 路径：

- `test_dfs_family_wall_turning.py` 大量用例仍向算法构造函数传入已不支持的 `initial_heading`，且其中的版本断言滞后；
- `test_edge_cruise.py` 仍断言旧版 `_edge_graph`、`_edge_cruise_stack` 字段；
- `test_edge_perimeter.py` 使用已移除的 `CellState.BOUNDARY`；
- 个别 CutDFS 测试仍假设旧版剪枝或撤离语义；
- 个别验证批次测试仍假设旧默认算法组合；
- `test_edge_wall_recontact.py` 的长轨迹断言与当前代码实际轨迹不一致，需要单独复核，不能通过放宽断言掩盖。

本批不通过修改算法实现来迎合这些过期测试。后续批次应先逐项确认测试意图：有效行为测试更新为当前 API；旧实现专属测试删除或改写为当前状态机测试；真实轨迹分歧单独进行基线复现。

## 本批未修改内容

- 没有修改 `algorithms/away.py` 或 Away 配置；
- 没有修改 Edge 外圈算法、状态编码、巡航起点或轨迹规则；
- 没有修改 CutDFS 剪枝和 BFS 路径选择；
- 没有修改地图加载、Simulator、Agent 历史记录；
- 没有把未经等价性证明的局部外圈更新写入正式实现。

## 下一批建议

第二批建议聚焦 Edge 外圈状态一致性与性能诊断：先修复/澄清 `(position, heading)` 的重入索引语义，建立完整重建与参考实现的逐状态对照，再实现可回退的增量维护原型。只有轨迹完全等价的局部更新才允许进入正式路径。
