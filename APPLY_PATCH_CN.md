# GOD BFS 增量补丁安装说明

本补丁只包含新增算法、两个必要的现有文件修改、示例配置、测试和说明文档。不包含 algorithms 中其他算法、maps、simulation、venv 或任何实验结果，不会用无关文件覆盖项目。

## 安装

1. 备份当前项目。
2. 将压缩包内容解压到项目根目录，保持目录结构并允许替换同名文件。
3. 确认新增 `algorithms/god_bfs.py`。
4. 确认更新了 `examples/run_experiment.py` 和 `experiments/experiment_config.py`。
5. 确认新增 `configs/experiments/god_bfs_oracle.json`。

## 运行

```powershell
python -m examples.run_experiment --config configs/experiments/god_bfs_oracle.json
```

## 批量实验

现有批量管理器不需要修改。`algorithm_pairs` 中双方均填写 `{"name":"god_bfs"}` 即可，单次配置验证器会检查双方必须同时使用 GOD。

## 测试

```powershell
python -m pytest -q tests/test_god_bfs.py
```

## 注意

GOD BFS 是完整地图 + 双方初始位置的全知集中式 oracle，作为理想信息条件下的最优上界。它不满足未知环境、无通信约束，论文中应单独标明这一点。
