# 单次实验配置

单次实验配置位于本目录，每个 JSON 文件描述一组地图、A/B 起点、算法和仿真参数。

运行指定配置：

```bash
python -m examples.run_experiment --config configs/experiments/<配置文件>.json
```

配置字段、支持的全部算法、方向参数及结果目录规则统一见 [`../README_CONFIG_CN.md`](../README_CONFIG_CN.md)。算法说明集中维护在该文档的“算法配置”表格中，本页不再重复列出或追加单独的算法说明。

运行前确认地图数据位于项目约定目录，且 JSON 中的地图名称、类别与本机文件一致。
`explore_edge_rooms_16_48_seed2031.json` 用于复现 rooms_16_48 上的 ExploreEdge 局部转向回归场景。
`explore_edge_random_low_32_seed2028.json` 用于复现 random_low_32 上的 ExploreEdge 空旷直行回归场景。

`away_dual_left_right.json` 为 Away 双智能体示例；`away_random_medium_48_seed2026.json` 用于 random_medium_48、seed2026、A右/up 与 B左/down 的实验。Away v3.3 的三行已探索 FREE 格数量优先级（左右侧行包含智能体身后的历史格）、BFS 路线检测豁免和继承回退规则统一见上面的配置总表。

`greedy_L_vs_wait.json`、`info_L_vs_wait.json`、`lat_L_vs_wait.json` 分别用于 Waiting for Mom 中 Greedy、Info、Lat 搜索者对固定等待者的单次实验。三种策略的相同地图/起点种子批量对照见 `configs/batches/waiting_for_mom_frontier_comparison.json`。

`movingai_source_map_example.json` 是原始 MovingAI 512×512 地图的单次实验模板，示例使用 `maze512-1-1.map`。将其中 `map.category` 和 `map.map_name` 改为 `maze`、`random` 或 `rooms` 目录下的其他原始地图文件名，即可复用相同实验参数。完整 51 张原始地图批次见 `configs/batches/movingai_source_maps.json`。

双 FBE-BT 示例为 `fbe_bt_dual.json`。
