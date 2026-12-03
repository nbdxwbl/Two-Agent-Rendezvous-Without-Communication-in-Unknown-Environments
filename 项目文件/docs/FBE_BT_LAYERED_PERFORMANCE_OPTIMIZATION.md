# FBE-BT 分层性能优化记录

## 优化约束

保留 FBE-BT 的前沿长度/距离评分、BT 轨迹采样时刻、样本过期条件、轨迹圆盘半径、衰减系数、BT 前沿生成周期、候选顺序、目标保持和动作选择。仅消除重复派生计算，并用数学等价的局部搜索替代全量扫描。

## 第一层：已知自由图增量维护与目标定向 BFS

此前每个决策步都从当前位置对全部已知自由格重新 BFS，构造完整 `parent`、`depth` 字典。静态地图且局部观测的模型下，新观测到的 FREE 格必然与当前可达已知自由区域相邻，因此只需在新 FREE 格出现时增量更新已知自由邻接图。邻接元组仍按原 FOUR 顺序构造，保持 BFS 的确定性平局规则。

选定候选前沿后，不再为每个候选扫描全部可达格子寻找最近接近点，而是对最终胜出的候选执行 BFS，并在首次命中接近点的完整层内按原 `(depth, squared_distance, coordinate)` 规则选择。更深层格子不可能优于已命中的较浅层格子。持久目标导航则只搜索到目标，不再构建整张 BFS 树。

## 第二层：几何与坐标计算

1. 普通 Frontier 的质心在构造时已缓存，决策循环直接读取，不再重复调用 GEOS `centroid`。
2. 点到候选折线距离改用 Shapely/GEOS 原生 `geometry.distance(Point)`，避免 Python 层逐段投影；与原手写点到折线欧氏距离保持相同几何定义。
3. `coordinates()` 使用 Shapely C 级 `get_coordinates` 提取 Polygon 外环坐标；多部件仍按原部件顺序递归拼接，Polygon 内环仍按历史实现忽略，保持原折线构造语义。
4. `sample()` 只在确实发生样本过期时重新过滤 BT 边界长度。两次过期更新之间边界几何不变，之前已经通过长度阈值的边界无需每个采样周期重复调用 GEOS `length`。

## 同轨迹验证

使用 `maze_corridor4_64`、双方 FBE-BT、起点 `(44, 1)` 与 `(56, 49)`、algorithm seed 2026、6200 步上限：

- 优化前：14.482 s，TIMEOUT，6200 步。
- 优化后：9.939 s，TIMEOUT，6200 步。
- 两版本 `steps.jsonl` 轨迹摘要 SHA-256 完全相同：`66766d73d7ac629ddbee76d93a05278640608561a6035bd1e9924d4077a57820`。
- 同一测试环境下耗时减少约 31.4%，约 1.46 倍加速。

以上时间是本轮固定环境下的重复性诊断数据；与用户电脑此前报告的 73.955 秒不是同机测试，不应直接计算跨设备加速倍数。

## 测试

- FBE-BT / frontier 专项测试：28 passed。
- 全项目：591 passed、1 failed、1 warning。唯一失败仍为既有 `test_verification_batch_manager.py::test_all_maps_verification_config_expands_all_active_registry_maps`，原因是配置实际算法名为 Explore-Edge，而测试断言仍期待 Greedy/Wait；本轮未改动该配置。
- 新增测试验证增量自由图与完整 BFS 的邻接顺序一致，以及定向 BFS 选择的接近点和首跳与原完整 BFS 的 argmin 结果一致。

## 尚存热点

BT 轨迹圆盘 `unary_union` 仍是显著热点。进一步减少它的调用次数需要改变几何并集的维护方式，必须以 GEOS 几何结果和整条动作轨迹一致为验收条件；本轮未使用栅格近似、降低采样频率或缩小圆盘半径。
