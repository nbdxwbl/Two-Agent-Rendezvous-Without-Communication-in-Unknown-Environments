# Dual-Agent Rendezvous Simulation

Chinese quick guide: [`README_CN.md`](README_CN.md).

Core code for the unknown-environment, no-communication, two-agent rendezvous project.

## 1. Requirements

- Python 3.11-3.13
- NumPy
- Matplotlib (map preview and optional live debugging only)
- pytest (development/testing only)

The uploaded core-code archive intentionally omitted the original `maps/` package and benchmark maps. **Restore the original `maps/` directory from the full project before running this code.** Do not replace that directory with a reconstructed version. The simulation imports `maps.base_map`, `maps.grid_map`, `maps.map_loader`, `maps.map_generator`, and `maps.generated_map_manager`.

## 2. Install and run

Run commands from the project root (the directory containing `algorithms/`, `simulation/`, and `examples/`).

```bash
python -m pip install -r requirements.txt
python -m examples.run_experiment
```

Run a named profile:

```bash
python -m examples.run_experiment --config configs/experiments/bfs_dual_left_right.json
```

For PyCharm, set the working directory to the project root and use the module name `examples.run_experiment`. The `-m` form takes a module name, not a filename: use `python -m examples.run_experiment`, not `python -m run_experiment.py`.

The default run mode is `headless`, which is the recommended mode for performance. `live` and `step` are optional debugging modes and will slow execution because they render a window during the run.

The grid-search policies are CPU-bound Python algorithms. The RTX 4060 is not currently used by BFS/DFS/Random Walk; the optimization therefore targets CPU work, memory copying, and disk I/O rather than GPU kernels.

## 3. Project parts

| Part | Responsibility |
|---|---|
| `algorithms/` | Policy interface and implemented BFS, DFS, and Random Walk strategies. `directional_search.py` contains shared direction ordering and known-map path helpers. |
| `simulation/` | Agent private memory, local observations, action resolution, synchronous simulation, rendezvous rules, and streaming record output. |
| `experiments/` | JSON configuration validation, reusable initial scenarios, result-folder management, searchable result indexes, and single-agent experiment helpers. |
| `tools/` | Standalone maintenance tools, including experiment-result deduplication; not part of the simulation hot path. |
| `maps/` | Original map package and map datasets. Not included in this core-only delivery; restore it from the full project. |
| `configs/experiments/` | Experiment profiles. Edit these JSON files to change map, starts, algorithms, seeds, limits, output location, and recording options. |
| `configs/scenarios/` | Reusable scenario records and their scenario index. Generated/managed by the scenario manager. |
| `visualization/` | Static map preview and optional live debugging view. Completed-run playback is handled by the separate DualAgentViewer application. |
| `examples/` | Main experiment entry point and small scenario-search/compatibility utilities. |
| `tests/` | Automated tests for maps, agents, algorithms, simulation, scenario management, recording, and visualization. |
| `docs/` | Model assumptions, algorithm descriptions, architecture, experiment planning, optimization/validation, and deduplication rules. |
| `results/experiments/` | Default generated experiment output. The folder is created automatically. |

Empty placeholder modules and hard-coded legacy demos were removed. No placeholder feature was implemented as part of this cleanup.

## 4. Experiment configuration

The standard profile is `configs/experiments/default_experiment.json`. Other JSON files are named experiment profiles using the same schema.

| Section | Parameters | Meaning |
|---|---|---|
| `experiment_name` | string | Human-readable experiment group name. |
| `map` | `source`, `category`, `map_name`, or generated-map fields | Select a Moving AI map, a simple test map, or generate a map. |
| `scenario` | `start_seed`, `agent_a_start`, `agent_b_start`, `require_distinct_starts`, `require_same_component`, `connectivity` | Select reproducible starts or specify both coordinates manually. Set both manual coordinates or leave both `null`. |
| `algorithms.agent_a` | `name`, `handedness`, `initial_heading` | Agent A policy and its direction preferences. |
| `algorithms.agent_b` | `name`, `handedness`, `initial_heading` | Agent B policy and its direction preferences. |
| `simulation` | `max_steps`, `algorithm_seed` | Use `2n` for twice the shared component size, or a fixed non-negative integer. A and B receive independent seed streams (`seed` and `seed + 1`). |
| `visualization` | `mode`, `interval_ms` | `headless` for normal runs; `live` or `step` only for debugging. GIF export has been removed. |
| `recording` | `flush_every_steps` | Flush the streaming step log after this many records. Lower values improve crash recovery; higher values reduce I/O overhead. |
| `output` | `root_dir` | Result root, relative to the project root unless absolute. Default: `results/experiments`. |

JSON does not support comments. Explanations for each setting are kept in `configs/experiments/README.md` so the experiment JSON remains valid and directly loadable.

## 5. Result directory and files

Every execution receives a unique run ID. Repeating the same configuration does **not** overwrite an earlier run.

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

- `experiment_metadata.json`: scientific conditions, identifiers, status, timing, and final statistics.
- `config_snapshot.json`: exact JSON configuration used for the run.
- `map_snapshot.map`: normalized map snapshot for later inspection and DualAgentViewer.
- `steps.jsonl`: one JSON object per step, including step 0; written incrementally.
- `trajectory.csv`: compact position/action/status series; written incrementally.
- `summary.json`: final summary and agent statistics.
- `experiment_index.csv`: Excel-friendly index for filtering and comparing runs.
- `experiment_index.json`: structured index for programmatic search.

The run folder preserves the filenames and JSONL step-record schema expected by DualAgentViewer. Select an individual run folder or the `results/experiments/` root in the viewer. Legacy `results/raw/simulations/` output is no longer used. The current runner writes to `output.root_dir` (default: `results/experiments`). Remove any old `results/raw/` directory manually after confirming it contains no data you need.

`SimulationRunManager.find_experiments(...)` searches the cached index. If result folders are moved, manually deleted, or copied outside the manager, call `rebuild_index()` once to refresh it.

## 6. Performance-oriented changes

- Agent decision snapshots are lazy, read-only, and step-bounded. They no longer sort/copy the complete known map, visited set, visit-count table, and trajectory at every time step.
- Built-in policies use `observation.known_state(position)` and `observation.has_visited(position)` rather than repeatedly materializing full dictionaries/sets.
- BFS uses a reverse-BFS distance field. The field is reused while the target and private map version remain unchanged, and invalidated when new knowledge is observed. Direction-priority tie-breaking remains explicit.
- Initial connected-component analysis shares one traversal when A and B start in the same component. Initial status no longer runs a redundant reachability traversal.
- Scenario records are reused for the same seeded/manual initial conditions.
- JSONL and CSV files stay open during a run and are flushed periodically. JSONL uses compact separators.
- The main experiment entry point disables duplicate in-memory `StepRecord`, observation-history, action-history, and blocked-action logs because the recorder streams every step to disk. The compact trajectory and visit state remain available to policies. Direct `Simulator`/`Agent` use retains histories by default for tests and interactive callers.
- Result indexes are updated incrementally. They are no longer rebuilt by recursively scanning every old run after each metadata update.
- Moving AI map lookup checks the configured category path first and only searches recursively as a fallback.

## 7. GIF removal and visualization

GIF generation, saved-run animation export, and the GIF-only replay entry point were removed. `visualization/trajectory_visualizer.py` remains only as an optional live debugging window. Use DualAgentViewer to inspect completed experiments step by step without generating animation files.

## 8. Tests and validation

Run:

```bash
python -m pytest -q
```

The full test suite requires the original `maps/` package. It was not present in the uploaded core-only archive, so restore it before running the complete map and end-to-end tests.


## Experiment result deduplication

The standalone maintenance command previews exact duplicate deterministic runs and, only after confirmation, removes duplicate run folders and updates both cached indexes. Preview mode creates no report by default. A successful cleanup writes one rolling `deduplication_report.csv`, overwriting the previous report; use `--report` to archive a separate report. It is not imported by the experiment runner. See `docs/experiment_deduplication.md` for the detailed rules.

```bash
python -m tools.deduplicate_results
python -m tools.deduplicate_results --apply
python -m tools.deduplicate_results --verify
```

Report policy: preview mode creates no report by default. A successful `--apply` cleanup writes one fixed `deduplication_report.csv`, replacing the previous report. Use `--report <path>` to explicitly archive a preview or cleanup report. Legacy timestamped reports are not automatically deleted; see `docs/deduplication_report_policy.md`.
