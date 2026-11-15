# Single-run profiles

Run a single experiment from the project root:

```bash
python -m examples.run_experiment --config configs/experiments/<profile>.json
```

Each JSON profile defines the map, A/B start scenario, policy configurations, step limit, recording, visualization, and output root.

The complete configuration reference, including one consolidated table for every supported algorithm, is maintained in [`../README_CONFIG_CN.md`](../README_CONFIG_CN.md). This page intentionally avoids duplicating algorithm descriptions so that algorithm behavior and parameters have one consistent reference.

Away examples: `away_dual_left_right.json` and `away_random_medium_48_seed2026.json`; see the consolidated algorithm table in `../README_CONFIG_CN.md`.
