# Experiment configurations

- `experiments/`: single-run JSON profiles.
- `batches/`: map × policy-pair × seed batch profiles.
- `scenarios/`: reusable map fingerprints and A/B start positions.

Use the short policy names documented in `README_CONFIG_CN.md`: `dfs`, `bfs`, `greedy`, `short_dfs`, `cut_dfs`, `god`, `random`, `demo`, `wait`. Left/right result labels use uppercase `_L` / `_R` suffixes.

Run a single profile with `python -m examples.run_experiment --config <profile>` or a batch with `python -m tools.batch_experiment_manager --config <batch>`.
