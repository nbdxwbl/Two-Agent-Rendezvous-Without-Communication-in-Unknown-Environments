# GOD 基准导入兼容性（v2.2.4）

## 支持的数据来源

- Run 文件夹：读取 `experiment_metadata.json` 与 `summary.json`。
- 常规批量 CSV：读取 `batch_*.csv`。
- 旧版轻量验证 CSV：兼容 `verification_*.csv`，从 `case_name` 补充稳定 `run_id`。
- ZIP：可包含 Run 文件夹、常规批量 CSV、旧版验证 CSV 或混合内容；轨迹 CSV 不会被误识别为批量汇总。
- 文件夹：支持 `results/experiments` 和 `results/verification` 等同时包含 Run 元数据或批量 CSV 的目录。

## GOD 算法名称

以下名称均视为 GOD 求解器：`god`、`god_bfs`、`god_bfs_oracle`，以及带方向后缀的 `god_R`、`god_L`、`god_bfs_R`、`god_bfs_L`、`god_bfs_oracle_R`、`god_bfs_oracle_L`。只有 A、B 两个智能体均为 GOD 时，才生成联合 GOD 基准。

## 最优步数

优先使用双方算法配置中的 `optimal_joint_rendezvous_steps`；其次读取 `god_optimal_steps` / `optimal_joint_rendezvous_steps`；最后在成功 GOD/GOD 行中使用实际 `steps`。若显式最优步数与实际步数不一致，则拒绝该记录。

## 严格匹配

匹配键由地图指纹、A/B 初始坐标、移动规则和汇合规则组成。CSV 中存在 `movement_rule`、`rendezvous_rule` 或 JSON `model_assumptions` 时优先读取。当前模型 v1.1 默认规则为 `four-neighbor` 与 `same-cell-or-manhattan-1`。旧版明确采用“可穿越对角线”规则的基准会保留为不同规则，不会错误匹配到曼哈顿距离 1 模型。

## 自动导入行为

- 从“导入批量 CSV”加载时，CSV 中的 GOD/GOD 行同时作为普通实验记录和 GOD 基准。
- 从“导入文件夹”加载时，自动扫描 Run 元数据及批量/验证汇总 CSV，并提取 GOD 基准。
- 从“导入 ZIP”加载时，自动扫描 Run 元数据及可识别的批量/验证 CSV，并提取 GOD 基准。
- 原始文件只读，不修改输入文件。
