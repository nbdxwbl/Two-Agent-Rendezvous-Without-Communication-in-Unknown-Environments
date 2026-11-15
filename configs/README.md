# Experiment configurations

- `experiments/`: single-run JSON profiles.
- `batches/`: map × algorithm-pair × seed batch profiles.
- `scenarios/`: reusable map fingerprints and A/B start positions.

The complete configuration reference is [`README_CONFIG_CN.md`](README_CONFIG_CN.md). It documents all supported algorithms in one consistent table, configuration fields, batch CSV naming, and the result directory layout.

Run a single profile with:

```bash
python -m examples.run_experiment --config configs/experiments/default_experiment.json
```

Preview or run a batch with:

```bash
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

Away profiles: `experiments/away_dual_left_right.json` and `experiments/away_random_medium_48_seed2026.json`. Compare Away with ExploreEdge using `batches/away_comparison.json` (12 cases). Counting and tie semantics are in the algorithm table of `README_CONFIG_CN.md`.
