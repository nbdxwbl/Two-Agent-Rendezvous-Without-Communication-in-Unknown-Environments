# FBE-BT 源码审计记录

## 审计对象

- 官方项目：`multirobot_exploration_rendezvous-journal`
- 官方启动配置：`launch/test_3_FBE_BT_big_2R.launch`
- 前沿搜索：`frontier_search/src/frontier_search.cpp` 与 `src/explore.cpp`
- 控制器：`scripts/move_controller.py`
- 轨迹与 BT 前沿：`scripts/blob_area.py`

本迁移继续使用算法名 `FBE-BT`。它是官方 ROS 项目中特定 FBE-BT 启动配置的二维栅格适配，不宣称与 ROS 连续导航轨迹逐点等价。

## 官方配置与关键常量

启动配置为 `semantic=off`、`formation=false`、`exploration=true`、`blobbing=true`。前沿搜索参数为 `potential_scale=3.0`、`gain_scale=1.0`、`min_frontier_size=1.5 m`。`blob_area.py` 使用 `raggio=1.5 m`、`coeff=0.003 s^-1`、每 2 秒更新一次轨迹、每 9 次衰减检查尝试生成 BT 前沿，几何精度为 0.05 m，BT 前沿最小长度为 1.5 m。

`move_controller.py` 的普通前沿长度取 Marker 点数乘 0.05 m；BT 前沿长度取 Shapely 几何长度。评分为 `gain_scale * frontier_length - potential_scale * robot_to_frontier_distance`。默认导航目标为前沿质心；同一目标持续存在时，move_base 目标不会每个控制循环都重新选取，`goal_rate=5` 只控制重复发送频率。连续超过 15 秒没有接近目标才将该前沿加入禁用表。若前沿列表为空，源程序会原地旋转并再次检查前沿；机器人持续不动超过 10 秒会尝试脱困，超过 60 秒会记为卡死。

## 通信边界

官方项目的 `pos_broadcast.py`、`pos_aggregator`、`cluster_controller.py` 以及 `move_controller.py` 中的集群领导者、他人前沿继承、访问轨迹合并等逻辑属于多机器人协作层。严格无通信实验不能启用这些功能。本项目每个智能体只使用自己的观测、轨迹和前沿状态；汇合判定由仿真器统一完成，仅用于终止实验，不反馈给策略。

## 本次代码修正

1. 前沿簇的种子和八邻接 BFS 现在使用确定性顺序，不再依赖 Python `set.pop()` 的未定义遍历顺序。否则被省略的初始 frontier cell、Marker 点序、折线质心和评分可能随运行变化。
2. 保留同一前沿的持久目标与已知自由格 BFS 路径，等价模拟 move_base 在目标到达/失效前持续执行同一目标，避免每轮重选目标导致左右反复切换。
3. 仅在离散栅格尺度下对“Marker 不含初始 frontier cell，导致单点簇没有 Marker 点”的情况使用点几何代理。该项是栅格适配，不是原始 ROS 代码行为。
4. 对所有候选被临时抑制时增加重新评估；若没有任何不同于当前位置的已知自由接近格，则 WAIT 是当前无未知格移动模型下的安全动作。该情况应作为诊断事件统计，而不是伪装成探索移动。
5. 保留轨迹衰减、半径、采样间隔、BT 前沿生成频率和评分权重。米/格与步长秒数仍是显式实验标定参数，不能从 DWA 最大速度推导出唯一真实速度。

## 无法完全等价的部分

- ROS 的 `move_base`、DWA、SLAM costmap 会连续规划并在机器人运动期间更新地图；本项目只能在离散步开始时选一个四邻接动作。
- 官方前沿点来自 0.05 m costmap，当前栅格每格对应 `meters_per_cell`，粗粒度会改变前沿簇、质心和最小尺寸阈值的离散效果。
- 官方轨迹位置由 odometry/TF 得到；当前模型用格中心和步间线性插值近似。
- 官方程序具有原地旋转、真实运动卡住检测和反向脱困；离散四方向模型没有连续朝向与速度控制，不能声称一比一复现这些执行层行为。
- 官方多机器人集群合并/共享地图行为已按无通信约束剥离，因此这是 FBE-BT 的独立运行迁移，不是原始完整多机器人系统。

## 验证

新增确定性前沿聚类测试。FBE-BT 专项测试、前沿算法测试、前沿优化测试及可选依赖测试均通过。全套测试 588 项通过、1 项失败；失败项为既有 `test_verification_batch_manager` 对默认验证批次算法名称的预期不匹配，与本次 FBE-BT 文件无关。

正式实验前仍需在同一组地图、起点和随机种子上记录每步目标、动作、WAIT 原因、前沿数、目标切换次数、轨迹样本数和覆盖率，排查任何长时间停滞。不能仅以 `move_count` 判断探索正常。
