# Scenario and Experiment Result Management

## 1. Scenario versus run

- A **Scenario** stores a reusable map identity, map fingerprint, initial positions, sampling seed, and start constraints.
- A **Run** stores one execution of two policy instances on a scenario, including parameters, random seeds, step records, trajectory, timing, and final summary.
- One scenario can be reused across multiple algorithms, algorithm parameters, and policy seeds.

## 2. Scenario reuse

For a seeded or manually specified scenario, the unified runner derives a stable scenario key from the map fingerprint and requested initial-condition settings. If that scenario already exists, it is reused after checking map identity and start-cell validity. This avoids repeatedly sampling connected components and rewriting the same scenario index.

When `scenario.start_seed` is `null` and no manual coordinates are supplied, a fresh random start sample is generated for each execution and saved under its realized start coordinates.

## 3. Result directory

Default root: `results/experiments/`.

```text
results/experiments/
├── experiment_index.json
├── experiment_index.csv
└── <algorithm_A>__<algorithm_B>/
    └── <map_id>/
        └── <experiment_name>/
            └── run_<timestamp>_seed<seed>_<token>/
                ├── experiment_metadata.json
                ├── config_snapshot.json
                ├── map_snapshot.map
                ├── steps.jsonl
                ├── trajectory.csv
                └── summary.json
```

The actual heading pair is stored in A/B order in run metadata and the result index (for example, `up_down` means A's algorithm seed selected up and B's selected down). It is recorded for analysis, not accepted as a configuration input, and does not create a directory level.

Each run is unique. Identical scientific conditions share a `condition_fingerprint`, but do not share or overwrite a run folder. This allows repeated trials and repeated seeds to be retained independently.

## 4. Index and retrieval

`experiment_index.csv` is intended for Excel filtering and comparison. `experiment_index.json` is intended for programmatic use. Index fields include algorithm pair, A/B heading pair, map, scenario, seeds, maximum steps, final status, step count, elapsed time, visit coverage, condition fingerprint, timestamps, and relative run path.

```python
from experiments.run_manager import SimulationRunManager

manager = SimulationRunManager("results/experiments")
records = manager.find_experiments(
    experiment_name="two_rooms_one_door_dfs",
    status="success_adjacent",
    map_id="maze512-32-0",
)
```

`find_experiments()` reads the existing index. If files were manually moved/deleted outside the manager, refresh once:

```python
manager.rebuild_index()
```

Load a single run by its unique ID without loading all step records:

```python
run = manager.load_run("run_...")
```

To explicitly load the full history into memory for analysis, use `load_run(run_id, load_steps=True)`. For large histories, prefer `iter_step_dicts(run_id)`.

## 5. DualAgentViewer compatibility

Each run folder retains the expected filenames: `map_snapshot.map`, `steps.jsonl`, `trajectory.csv`, `experiment_metadata.json`, and `summary.json`. `config_snapshot.json` is an additional reproducibility file. The JSONL record schema is unchanged.

Select either an individual run folder or the `results/experiments/` root in DualAgentViewer.
