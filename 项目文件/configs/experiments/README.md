# Single-run profiles

Run a single experiment from the project root:

```bash
python -m examples.run_experiment --config configs/experiments/<profile>.json
```

Each JSON profile defines the map, A/B start scenario, policy configurations, step limit, recording, visualization, and output root.

The complete configuration reference, including one consolidated table for every supported algorithm, is maintained in [`../README_CONFIG_CN.md`](../README_CONFIG_CN.md). This page intentionally avoids duplicating algorithm descriptions so that algorithm behavior and parameters have one consistent reference.

Away v3.3 examples: `away_dual_left_right.json` and `away_random_medium_48_seed2026.json`; the per-decision explored-cell-count priority (complete side rows include cells behind the agent), BFS-route detection bypass, inherited dead-end backtracking, and disabled-during-fallback behavior are documented in the consolidated algorithm table in `../README_CONFIG_CN.md`.

`movingai_source_map_example.json` demonstrates a single run on an original 512x512 MovingAI map (`maze512-1-1.map`). Change `map.category` and `map.map_name` to select another source map. The full 51-map source batch is `configs/batches/movingai_source_maps.json`.

Use `fbe_bt_dual.json` for two FBE-BT agents.
