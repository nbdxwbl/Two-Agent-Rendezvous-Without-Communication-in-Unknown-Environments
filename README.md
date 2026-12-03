# Two-Agent Rendezvous Without Communication in Unknown Environments

Simulation and analysis tools for studying how two agents can rendezvous in an unknown grid environment while exploring independently, without communication.

本仓库包含双智能体无通信汇合仿真项目，以及用于导入、分析和回放实验结果的桌面可视化工作台。早期直接放在仓库根目录的项目副本已整理到下方两个文件夹中。

## Repository contents

- [`项目文件/`](项目文件/) — Python simulation framework, algorithms, experiment configurations, maps, tests, and experiment runners.
- [`实验可视化程序/`](实验可视化程序/) — desktop workbench for importing experiment outputs, comparing metrics, inspecting maps, and replaying agent trajectories.

## Simulation project

The simulator uses four-neighbor grid maps. Each agent relies on its own observations and exploration history. The repository includes DFS-based strategies, shortest-path backtracking, frontier exploration, greedy and information-aware planners, latency-aware planning, and baseline strategies such as BFS, random walk, wait, and centralized GOD.

To install the simulator dependencies and run an example from the repository root:

```bash
python -m pip install -r 项目文件/requirements.txt
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
```

Batch experiment configurations are under `项目文件/configs/batches/`. Experiment outputs are written under `项目文件/results/` according to each configuration. The project README and configuration guide in `项目文件/` describe available options and algorithms in more detail.

## Visualization workbench

The workbench imports batch CSV files, experiment run folders, and ZIP archives. It supports filtering and comparing runs, viewing experiment metrics, synchronizing map views, and replaying trajectories.

On Windows, run `实验可视化程序/run_windows.bat` to start the source version. For a manual setup, install `实验可视化程序/requirements.txt` and run `python 实验可视化程序/main.py`. The folder also contains scripts for building a Windows desktop application.

The workbench reads experiment outputs produced by the simulation project. Keep the original run folders or ZIP archives available when you want to inspect detailed trajectories.

## Repository hygiene

Virtual environments, IDE state, build products, caches, and generated experiment result collections are excluded from the repository. Reproducible source code, configuration files, maps, documentation, and tests are kept with their respective project.