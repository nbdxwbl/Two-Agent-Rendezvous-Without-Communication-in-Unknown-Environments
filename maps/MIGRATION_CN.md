# maps v1.1 替换与项目配置迁移说明

## 1. 替换方式

1. 先备份项目原来的 `maps/`。
2. 解压本包到项目根目录，得到新的 `maps/` 文件夹；或仅用压缩包中的 `maps/` 替换原文件夹。
3. 不要覆盖项目根目录的 `.venv/`、`.idea/`、`configs/`、`results/`。
4. 新增地图注册表接口不要求修改仿真核心；旧的 `GridMap` / `load_movingai_map` / `generate_random_map` 调用仍可使用。

## 2. 必须更新默认实验地图配置

旧配置引用 `maze512-1-0.map` 和 `maze-map` 文件夹。新活动地图的类别文件夹改为 `maze` / `random` / `rooms`，所以请将 `configs/experiments/default_experiment.json` 的 map 部分改为：

```json
"map": {
  "source": "movingai",
  "map_name": "maze_corridor1_32.map",
  "category": "maze"
}
```

其他正式地图可选：

- `maze_corridor2_48.map`，category=`maze`
- `maze_corridor4_64.map`，category=`maze`
- `random_low_32.map` / `random_medium_48.map` / `random_high_64.map`，category=`random`
- `rooms_8_32.map` / `rooms_16_48.map` / `rooms_32_64.map`，category=`rooms`

当前 `examples/run_experiment.py` 会在 `maps/benchmarks/movingai/<category>/` 下按文件名查找地图，以上配置与现有解析逻辑兼容。

## 3. 场景缓存需要处理

旧 `configs/scenarios/movingai/` 中的场景 JSON 记录了旧 512×512 地图路径、地图指纹和初始坐标。它们不能直接用于新裁剪地图，因为尺寸、内容、坐标空间和 SHA-256 均已变化。

建议将旧场景目录和 `scenario_index.json/csv` 备份后清空，再使用 `examples/scenario_demo.py` 或项目场景管理器，为新 map ID 重新生成场景。不要把旧场景坐标直接套到新地图。

如果仍需保留旧场景作为历史记录，可以归档到项目外部，而不是放在当前活动场景索引中。

## 4. 旧实验结果

本 maps 包不删除或迁移 `results/`。旧实验结果中的地图指纹仍对应旧地图文件；为保证可追溯，建议旧结果与旧地图来源记录一起归档。新地图实验会产生新的地图指纹和实验条件指纹。

## 5. 检查命令

```powershell
python -c "from maps import MapRegistry; r=MapRegistry(); print([(m['map_id'],m['width'],m['height']) for m in r.list_maps()])"
python -m pytest -q maps/tests
```
