# Experiment profile guide

All profiles use the same JSON schema. Keep experimental variables in the JSON profile; do not duplicate the main settings in demo scripts.

## Sections

- `experiment_name`: grouping label used in the result directory and index.
- `map.source`: `movingai`, `simple_test`, or `generated`.
  - `movingai`: provide `category` and `map_name`.
  - `simple_test`: provide `category` and `map_name` under the project's simple-test map folder.
  - `generated`: provide `name`, `width`, `height`, `obstacle_ratio`, `seed`, `ensure_connected`, `connectivity`, `min_free_cells`, and `max_attempts`.
- `scenario.start_seed`: reproducible start-position sampling seed. Set to `null` for a fresh random sample on each run. For manual starts, set both `agent_a_start` and `agent_b_start` to `[x, y]`.
- `scenario.require_distinct_starts`: require A and B to start in different cells.
- `scenario.require_same_component`: require both starts to belong to one connected free-cell component.
- `scenario.connectivity`: the current simulator supports `4` only.
- `algorithms.agent_a` and `algorithms.agent_b`: choose `random_walk`, `bfs`, `dfs`, or `scripted_demo` (the last is only a pipeline smoke test). BFS/DFS accept `handedness` (`left` or `right`) and `initial_heading` (`up`, `right`, `down`, `left`).
- `simulation.max_steps`: `2n` or a fixed non-negative integer. `2n` means twice the number of free cells in the shared four-connected component.
- `simulation.algorithm_seed`: reproducible policy seed; Agent B receives the next integer seed. `null` means unseeded.
- `visualization.mode`: `headless` for experiments; `live` and `step` are debugging modes. GIF export is not supported.
- `recording.flush_every_steps`: periodic flush interval for JSONL/CSV. Default `256`.
- `output.root_dir`: result root, default `results/experiments`.

## Suggested workflow

1. Copy `default_experiment.json` to a new profile file.
2. Change only the map, scenario, policy, or seed variables required by that experiment group.
3. Keep `experiment_name` stable for one logical group; each execution is still saved as a unique run.
4. Run from the project root with `python -m examples.run_experiment --config configs/experiments/<profile>.json`.
5. Use `experiment_index.csv` to filter and compare completed runs.

JSON files intentionally contain no comments so they remain valid input. This guide is the parameter explanation.

For a short Chinese-language parameter guide, see `README_CN.md` in this directory.
