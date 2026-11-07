# Configuration files

- `experiments/`: validated single-run JSON profiles. See `experiments/README.md`.
- `batches/`: map × algorithm-pair × seed experiment plans. See `batches/README_CN.md`.
- `scenarios/`: reusable map fingerprints and A/B start positions maintained by `ScenarioManager`.

Run a single profile from the project root:

```bash
python -m examples.run_experiment --config configs/experiments/default_experiment.json
```

Run a batch:

```bash
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```
