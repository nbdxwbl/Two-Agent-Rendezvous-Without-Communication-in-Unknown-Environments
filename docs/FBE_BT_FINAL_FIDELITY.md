# FBE-BT 最终保真修复说明

本次修复以用户提供的官方 `multirobot_exploration_rendezvous-journal` 源码为依据，重点对照 `scripts/move_controller.py`、`scripts/blob_area.py`、`frontier_search/src/frontier_search.cpp` 和 `frontier_search/include/explore/costmap_tools.h`。保留项目对外算法名 `FBE-BT`。

## 本次修正

1. **普通 Frontier 发现顺序**：从全局未知格坐标排序改为以智能体当前位置为根的四邻接 BFS；四邻接次序按源码 `left, right, y-1, y+1`，前沿簇使用源码八邻接扩展次序。保留 C++ `buildNewFrontier` 的种子计入 size/质心但不进入 Marker.points 的规则。
2. **前沿禁用**：改为对所有普通及 BT Frontier 的 Marker 几何质心执行 `visited_area.contains(Point(centroid))` 等价判断，并以质心坐标作为永久禁用键；移除“整个簇所有格子都被覆盖才禁用”及自动重新启用最佳禁用前沿的非源码规则。
3. **轨迹覆盖判断**：空间桶只用于筛选附近样本，最终由同一半径的 Shapely buffer `contains` 执行几何判断，避免圆形距离近似改变边界点判定。
4. **前沿超时**：移除原来的“四步无位移”规则，恢复源码 15 秒目标距离未改善超时语义；按项目的 `seconds_per_step = meters_per_cell / 0.3` 映射仿真时间。超时后永久禁用该 Frontier 并重新选目标。
5. **BT 过期轨迹生成**：修正官方源码中的一处集合运算矛盾，详见下节。

## 官方源码中的 BT 生成表达式问题

官方 `blob_area.py` 写为：

```python
 diff = expired_union.difference(blob_area_full)
 frontier = blob_area_full.intersection(diff)
```

按集合/几何运算定义，`diff` 已经排除了 `blob_area_full`，所以 `blob_area_full.intersection(diff)` 在精确几何下必为空。该表达式无法生成非空 BT 前沿。本迁移版将其修正为 `set_precision(diff, 0.05)`，即保留“已过期轨迹覆盖、但不再被当前保留轨迹覆盖”的区域，作为待重新探索的 BT 区域。**这是对上游源码疑似逻辑错误的明确修正，不是逐字节复刻上游 bug。**

## 无法完全等价的模型适配

- 官方 `move_base` 接收连续世界坐标的 Frontier 质心，并由 ROS 全局/局部规划器和 DWA 执行；本项目只能四邻接同步移动，因此将连续目标转换为已知自由格中的离散接近目标。运动轨迹不可能与 ROS/DWA 逐步相同。
- 官方轨迹点来自真实 odometry/TF，每 2 秒采样；本项目按离散步的时间标定，在相邻格中心之间线性插值。采样时间间隔和轨迹衰减参数保留，但物理轨迹是离散模型下的插值。
- 官方 `updateMyPose` 的 10 秒原地卡住反向 `cmd_vel` 和 60 秒 `BLOCCATO` 依赖连续朝向、速度控制及里程计。本项目没有原地旋转/反向速度动作，无法忠实执行；本次不再用“四步 WAIT”伪装成等价机制。
- 官方 `updateGoal` 在确实没有 Frontier 时旋转机器人 3 秒并重新扫描；本项目每步已获得四邻格观测且没有原地旋转动作，因此只能在无候选目标时等待。这是仿真动作空间限制。
- 官方源码的 `test_3_FBE_BT_big_2R.launch` 文件名含 `2R`，但 launch 内容实际 `how_many_robot=3` 并启动三个机器人。本项目按用户的双智能体实验条件运行两名独立智能体，不复刻该 launch 文件的三机器人数量。

## 不能宣称的结论

本版本是 **FBE-BT 的无通信同步离散栅格迁移版**，不是 ROS 原始运行环境的完全等价复现。普通 Frontier 搜索和 BT 几何核心已按源码对齐/修正；连续导航、真实里程计和旋转脱困仍属于模型适配差异。尤其 BT 集合表达式的修正必须在论文中披露。

## 验证

- 新增/调整了 Frontier 顺序、轨迹包含判断、BT 非空生成和衰减路径测试。
- 全项目测试：608 项通过，1 项失败。失败项为原项目已有的 `test_verification_batch_manager` 算法名称预期与当前配置不一致，与本次 FBE-BT 文件无关。
