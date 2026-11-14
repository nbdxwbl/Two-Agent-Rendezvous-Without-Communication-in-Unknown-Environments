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
