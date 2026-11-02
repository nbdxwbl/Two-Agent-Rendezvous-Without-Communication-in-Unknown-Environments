# 未知环境无通信双智能体汇合策略研究与仿真

本仓库用于本科毕业设计「未知环境无通信双智能体汇合策略研究与仿真」。项目采用模块化结构，将地图、探索策略、仿真环境、实验组织、结果保存和可视化分开管理。

> 当前版本仅搭建项目框架。所有 Python 模块均为占位文件，不包含地图生成、探索算法、移动规则或仿真逻辑。后续按研究进度逐步实现。

## 1. 项目结构

```text
Graduation_Design_Code_Practice/
├── README.md
├── .gitignore
├── requirements.txt
├── main.py
├── maps/
│   ├── __init__.py
│   ├── base_map.py
│   ├── grid_map.py
│   ├── map_generator.py
│   ├── map_loader.py
│   ├── presets/
│   └── generated/
├── algorithms/
│   ├── __init__.py
│   ├── base_algorithm.py
│   ├── random_walk.py
│   ├── bfs.py
│   ├── dfs.py
│   └── frontier_exploration.py
├── simulation/
│   ├── __init__.py
│   ├── agent.py
│   ├── environment.py
│   ├── movement.py
│   ├── rendezvous.py
│   └── simulator.py
├── experiments/
│   ├── __init__.py
│   ├── experiment_config.py
│   ├── experiment_runner.py
│   ├── batch_runner.py
│   └── metrics.py
├── configs/
│   ├── maps/
│   ├── algorithms/
│   └── experiments/
├── results/
│   ├── raw/
│   ├── processed/
│   ├── summaries/
│   ├── figures/
│   └── tables/
├── visualization/
│   ├── __init__.py
│   ├── map_visualizer.py
│   ├── trajectory_visualizer.py
│   └── result_visualizer.py
├── tests/
│   ├── __init__.py
│   ├── test_maps.py
│   ├── test_algorithms.py
│   ├── test_agents.py
│   ├── test_simulation.py
│   └── test_experiments.py
├── utils/
│   ├── __init__.py
│   ├── random_seed.py
│   ├── logging_config.py
│   └── path_utils.py
└── docs/
    ├── architecture.md
    ├── model_assumptions.md
    └── experiment_plan.md
```

## 2. 各模块职责

### 根目录文件

- **main.py**：项目统一入口。后续只负责读取实验配置并调用实验运行器，不直接编写地图、算法或仿真细节。
- **README.md**：项目说明、目录职责、开发约定和运行说明。
- **requirements.txt**：记录项目使用的第三方 Python 依赖。当前没有预先指定依赖，确定使用的库后再添加。
- **.gitignore**：排除虚拟环境、缓存、临时日志和体量较大的临时实验数据。

### maps/：地图模块

负责地图表示、地图生成、地图读取和地图文件管理。

- **base_map.py**：地图基础抽象与通用约定。
- **grid_map.py**：二维栅格地图的数据结构、坐标和单元属性。
- **map_generator.py**：生成随机地图或按指定规则构造地图。
- **map_loader.py**：读取、校验和转换地图文件。
- **presets/**：保存手工设计或正式实验采用的固定地图。
- **generated/**：保存需要复现实验的程序生成地图。临时随机地图不必全部长期留存。

地图文件与地图生成代码分开管理。正式实验使用的地图应具有稳定的名称或编号。

### algorithms/：探索策略模块

负责根据智能体当前允许获得的信息，选择下一步动作。

- **base_algorithm.py**：定义各探索策略共同遵循的接口和输入输出约定。
- **random_walk.py**：随机游走基线策略的预留位置。
- **bfs.py**：广度优先搜索策略的预留位置。
- **dfs.py**：深度优先搜索策略的预留位置。
- **frontier_exploration.py**：基于已知区域边界/前沿的探索策略预留位置。

不同策略应使用统一接口，便于在同一地图和实验条件下替换、比较。BFS、DFS 等方法在本课题中只能依据已探索或已观测到的信息工作，不得直接读取完整真实地图。

### simulation/：仿真模块

负责把地图、智能体和探索策略组织成完整的仿真过程。

- **agent.py**：智能体状态，包括位置、历史轨迹、已知信息和局部观测等。
- **environment.py**：仿真环境，持有真实地图并提供受控观测与环境反馈。
- **movement.py**：移动、边界检查、障碍碰撞等规则。
- **rendezvous.py**：双智能体汇合判定、终止条件及汇合事件记录。
- **simulator.py**：控制仿真时间步、调用策略、执行动作并推进实验。

**核心约束：真实地图属于仿真环境；智能体只能获得模型假设允许的局部观测和自身历史信息。** 两个智能体不能通过共享位置、消息或共享内部状态进行通信。环境负责执行和记录，不应把完整地图信息泄露给探索策略。

### experiments/：实验组织模块

负责配置实验、运行单次或批量实验，并计算实验指标。

- **experiment_config.py**：实验参数与实验条件的统一定义。
- **experiment_runner.py**：执行一次完整实验。
- **batch_runner.py**：按地图、策略、参数组合和随机种子批量运行实验。
- **metrics.py**：集中计算成功与否、汇合步数、移动距离、探索覆盖等候选指标；最终指标以研究方案确定的定义为准。

「某个智能体静止」、「两个智能体是否同时移动」等实验条件应由实验配置控制，不要写死在某一个算法文件中。

### configs/：配置文件模块

保存可调整的实验配置，与 Python 逻辑代码分离。

- **maps/**：地图尺寸、障碍比例、地图编号等地图配置。
- **algorithms/**：策略参数配置。
- **experiments/**：实验组合、重复次数、最大步数、随机种子等配置。

配置格式可在实现阶段统一选用 JSON 或 YAML；同一类配置应保持格式一致。

### results/：实验结果模块

保存实验输出，建议每次实验使用唯一的实验编号，避免覆盖。

- **raw/**：原始轨迹、逐步状态和单次实验原始记录。
- **processed/**：清洗、整理或转换后的数据。
- **summaries/**：单次实验或多次重复实验的统计汇总。
- **figures/**：地图、路径、覆盖情况和指标图表。
- **tables/**：用于论文的统计表格。

建议在每个实验结果目录中同时保存实验配置、随机种子和指标文件，使结果可以追溯和复现。临时原始数据默认不纳入 Git；正式汇总、关键图表和必要的复现实验文件应妥善备份。

### visualization/：可视化模块

- **map_visualizer.py**：绘制地图、障碍物和可通行区域。
- **trajectory_visualizer.py**：绘制两个智能体的运动轨迹、起点、终点和汇合位置。
- **result_visualizer.py**：绘制不同地图、策略和实验条件下的结果对比。

可视化只负责展示，不应改变仿真结果或算法决策。

### tests/：测试模块

- **test_maps.py**：地图尺寸、边界、障碍物和地图读取测试。
- **test_algorithms.py**：策略输入输出和合法动作测试。
- **test_agents.py**：智能体状态与观测约束测试。
- **test_simulation.py**：移动、碰撞、时间步和汇合判定测试。
- **test_experiments.py**：实验配置、重复运行和结果保存测试。

### utils/：通用工具模块

- **random_seed.py**：统一设置和记录随机种子。
- **logging_config.py**：统一日志格式和日志级别。
- **path_utils.py**：统一处理项目路径和结果目录。

通用工具不应承载具体探索策略或仿真业务逻辑。

### docs/：研究文档模块

- **architecture.md**：记录程序模块关系和数据流。
- **model_assumptions.md**：记录未知环境、无通信、观测范围、移动规则等模型假设。
- **experiment_plan.md**：记录实验变量、对照组、评价指标和实验步骤。

## 3. 建议的数据流

```text
main.py
  -> experiments/experiment_runner.py
  -> configs/ 读取实验条件
  -> maps/ 加载或生成地图
  -> simulation/simulator.py
       -> agent.py 获取自身状态与允许的观测
       -> algorithms/ 选择下一步动作
       -> environment.py / movement.py 执行动作并反馈
       -> rendezvous.py 判断是否汇合
  -> experiments/metrics.py 计算指标
  -> results/ 保存数据
  -> visualization/ 生成图表
```

## 4. 命名规范

1. 文件名、目录名和 Python 模块名使用小写英文及下划线，即 **snake_case**，例如 `map_generator.py`。
2. 类名使用 **PascalCase**，例如 `GridMap`、`Agent`、`RendezvousSimulator`。
3. 函数和变量使用 **snake_case**，例如 `generate_map`、`agent_position`。
4. 常量使用全大写加下划线，例如 `DEFAULT_MAX_STEPS`。
5. 测试文件统一以 `test_` 开头。
6. 地图和实验使用稳定编号，例如 `map_001`、`exp_001`；不要使用「最终版」「最新」等容易产生歧义的名称。
7. 智能体统一称为 `agent_a` 和 `agent_b`，避免同一概念出现多种命名。

## 5. 开发与实验约定

- 先定义模型假设和接口，再实现具体算法。
- 新增探索策略时，遵循 `base_algorithm.py` 中最终确定的统一接口。
- 算法只能使用智能体允许获得的信息；真实地图仅供环境执行、碰撞检测和实验评估使用。
- 对比算法时，尽量固定地图、起点、移动规则、最大步数和随机种子等条件。
- 每次实验记录地图编号、策略名称、参数、随机种子、实验条件和结果。
- 修改一个相对独立的功能并确认可用后，进行一次 Git Commit。

## 6. 当前框架状态

当前只创建了目录、占位模块和说明文档。尚未实现：地图数据结构与地图生成、智能体观测和记忆机制、探索算法、移动与汇合判定、实验运行、指标计算、结果保存、可视化和自动化测试。

因此，当前 `main.py` 还不能运行完整仿真。后续应按模块逐步实现，不要把所有功能一次性写进主程序。

## 7. PyCharm 与 Git 使用

本项目采用本地 Git 即可，不要求连接 GitHub。建议每完成一个独立功能就 Commit，并使用清晰的提交说明，例如：

- `init: create project scaffold`
- `feat: add grid map representation`
- `feat: implement agent observation`
- `feat: add rendezvous detection`
- `exp: add baseline comparison`

不要将 `.venv/`、Python 缓存和临时实验数据提交到 Git。Git 的本地提交也不是异地备份，重要阶段仍应将项目备份到其他磁盘或可靠的云端位置。

## 6. 实验场景管理

`experiments/scenario_manager.py` 负责生成、保存、加载和校验可复用的实验场景。
先固定地图、两个智能体的初始位置、随机种子和连通性约束，再让不同探索算法读取同一场景进行对比。

- 示例入口：`examples/scenario_demo.py`
- 场景配置保存位置：`configs/scenarios/`
- 地图预览保存位置：`results/figures/`
- 详细说明：`docs/scenario_management.md`

场景 JSON 保存两个智能体的固定初始坐标和地图内容指纹。复用场景时会校验地图尺寸、地图指纹和起点合法性，避免不同算法使用不同初始条件。


## 实验场景管理与检索

实验场景由 `experiments/scenario_manager.py` 统一管理。场景 JSON 按 `地图来源/地图编号/` 分类保存，文件名包含地图编号、连通性、起点约束、随机种子和场景编号。

- 创建/复用场景：`examples/scenario_demo.py`
- 按地图和条件查找场景：`examples/search_scenarios.py`
- JSON 场景文件：`configs/scenarios/`
- 自动维护的程序索引：`configs/scenarios/scenario_index.json`
- 可用 Excel 筛选的索引：`configs/scenarios/scenario_index.csv`
- 详细说明：`docs/scenario_management.md`

将 `SCENARIO_ID = None` 设置为自动分配下一个编号。创建后，多个算法应读取同一个场景 JSON 中保存的 A、B 坐标，而不是各自重新生成初始位置。
