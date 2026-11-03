# PROJECT HANDOFF — Dual-Agent Rendezvous Research

Updated: 2026-11-03

## 0. Project identity

- Project title: **未知环境无通信双智能体汇合策略研究与仿真**
- English working name: `Dual-Agent Rendezvous in Unknown Environments Without Communication`
- Project directory: `Graduation_Design_Code_Practice`
- Development environment: Windows + PyCharm; project-local `.venv`
- Version control: local Git only; no remote repository is required.
- User is a Python/Git beginner. Prefer exact file paths, complete replacement files, and PyCharm click-run instructions.

## 1. Research problem and confirmed model

Two agents start at fixed cells in a static 2-D grid. The map is initially unknown to both agents. They do not communicate, share positions, or share private memories. Each agent explores using only its own local observations and memory. The simulator has the ground-truth map and performs global rendezvous evaluation, but strategies do not receive that information.

Confirmed rules:

1. Grid coordinates are `(x, y)`, origin at top-left; `x` increases right and `y` increases down.
2. Movement is four-directional: up, down, left, right. `WAIT` is also available.
3. Each observation contains exactly five coordinates: center, up, right, down, and left. Diagonal cells are not observed.
4. Obstacles and map boundaries are directly observable. An out-of-map neighbor is returned as `BOUNDARY` without requiring a failed move.
5. Each agent has independent known-cell memory, visited cells, visit counts, trajectory, action history, and observation history.
6. Both policies decide from snapshots of the same pre-step state. Both actions are collected before either movement is applied.
7. A move into an obstacle or beyond the boundary leaves the agent in place and records `BLOCKED_OBSTACLE` or `BLOCKED_BOUNDARY`. `WAIT` is recorded separately.
8. Rendezvous succeeds when final positions are identical or orthogonally adjacent (Manhattan distance <= 1).
9. Different four-connected start components terminate immediately as `UNREACHABLE`.
10. `max_steps` is a per-experiment non-negative integer. Reaching the limit without rendezvous results in `TIMEOUT`.
11. The map is static during a run. The simulator uses a private read-only copy of the input map.
12. A and B must use separate strategy instances to prevent accidental sharing of policy-local state.

The full specification is in `docs/model_assumptions.md`.

## 2. Current architecture and implementation

- `maps/`: GridMap, map loading/generation, connectivity, and fingerprints.
- `maps/generated_map_manager.py`: stores generated maps by generation-condition fingerprint. Identical generation parameters reuse/replace one file; different parameters receive different deterministic filenames.
- `algorithms/`: base interface, Random Walk, direction-priority BFS and DFS are implemented. A standalone global Frontier Exploration policy remains future work; BFS/DFS currently use local unexplored-frontier prioritization.
- `simulation/`: Agent, Environment, Movement, Rendezvous, Simulator, typed records, and recorder are implemented.
- `experiments/scenario_manager.py`: stores reusable initial conditions and maintains scenario JSON/CSV indexes.
- `experiments/experiment_config.py`: loads and validates the unified experiment JSON.
- `experiments/run_manager.py`: stores named experiment results using condition fingerprints, maintains experiment JSON/CSV indexes, and loads/searches results. New results have no sequential `RUN_######` ID.
- `visualization/trajectory_visualizer.py`: live view, single-step-compatible view, saved-history replay, and GIF export.
- `examples/run_experiment.py`: unified experiment entry point.
- `examples/replay_simulation.py`: replay by experiment name and optional condition fingerprint.

### 2.1 Unified configuration

Edit:

```text
configs/experiments/default_experiment.json
```

Run:

```powershell
python -m examples.run_experiment
```

Or:

```powershell
python -m examples.run_experiment --config configs/experiments/my_experiment.json
```

Configuration sections:

- `experiment_name`: primary human-readable grouping/search key.
- `map`: source (`generated`, `simple_test`, `movingai`), map identity, or random-map generation parameters.
- `scenario`: start seed or manual A/B coordinates, plus start constraints.
- `algorithms`: separate policy name and parameters for A and B.
- `simulation`: algorithm seed and maximum steps.
- `visualization`: `live`, `step`, `headless`, or `gif`, plus playback/GIF settings.

The runner registers `random_walk`, `bfs`, `dfs`, and `scripted_demo`. `scripted_demo` is only a fixed-action pipeline smoke-test policy. BFS/DFS accept `handedness` and `initial_heading` in each agent policy configuration.

### 2.2 Scenario naming

The new unified workflow does not allocate sequential `SCN_001` numbers. It derives a stable scenario key from map fingerprint/source/ID, start seed or manual positions, and initial-position constraints. Identical initial conditions map to the same scenario file and are replaced; different conditions get a different key.

`ScenarioManager.next_scenario_id()` remains only for compatibility with older scripts/tests and existing saved scenario files. The new unified runner does not call it. Existing `SCN_###` records remain readable and are not automatically deleted.

### 2.3 Experiment result naming and duplicate handling

New results are stored as:

```text
results/raw/simulations/
├── experiment_index.json
├── experiment_index.csv
└── <experiment_name>/
    └── <condition_fingerprint_prefix>/
        ├── experiment_metadata.json
        ├── map_snapshot.map
        ├── steps.jsonl
        ├── trajectory.csv
        ├── summary.json
        └── animation.gif
```

The scientific condition fingerprint includes model version/assumptions, map source/ID/content fingerprint, scenario and start coordinates, A/B algorithms and their configurations, algorithm seeds, and maximum steps. Visualization mode/speed does not affect the scientific fingerprint.

- Same experiment name + same scientific conditions: replace the previous result directory.
- Same experiment name + different conditions: retain a separate fingerprint directory.
- Different experiment names: keep results in separate name directories.
- Search by `SimulationRunManager.find_experiments("experiment_name")` or open `experiment_index.csv`.
- If one name has multiple condition sets, use the `condition_fingerprint` from the index to load/replay the desired result.

Legacy `RUN_######` folders and `run_metadata.json` files are left untouched. The manager can still read legacy run IDs through `load_run()`, but new runs do not create them.

### 2.4 Generated-map naming

`maps/generated_map_manager.py` names generated maps using a hash of generation conditions. Same map name and same generation conditions rewrite the same `.map` and sidecar `.json`; different conditions produce a different filename. This avoids overwriting a different generated map merely because the user reused a display name.

## 3. Useful commands

Run all tests:

```powershell
python -m pytest -q
```

Run the unified default experiment:

```powershell
python -m examples.run_experiment
```

Replay a saved experiment after editing `EXPERIMENT_NAME` in `examples/replay_simulation.py`:

```powershell
python -m examples.replay_simulation
```

`examples/simulation_demo.py` is retained as a compatibility alias to the unified default experiment entry point.

## 4. Current research-algorithm status

- `algorithms/base_algorithm.py`: implemented common `select_action(AgentObservation)` interface.
- `algorithms/random_walk.py`: implemented uniform random walk over known-free orthogonal neighbors. Revisits and immediate backtracking are allowed; if no known-free neighbor exists, the agent chooses WAIT.
- `algorithms/bfs.py`: implemented `BreadthFirstExplorationPolicy`, `LeftPriorityBFS`, and `RightPriorityBFS`. Each agent maintains an independent FIFO queue, expands known-free undiscovered neighbors in relative L-F-R-B / R-F-L-B order, and uses a separate BFS shortest-path routine over its own known-FREE cells to physically reach the queue head. It moves one edge and replans each step. Queue operations are not movement steps.
- `algorithms/dfs.py`: implemented `DepthFirstExplorationPolicy`, `LeftPriorityDFS`, and `RightPriorityDFS`. Each agent maintains an independent DFS stack, discovered set, and parent map; it chooses known-free undiscovered neighbors by relative left/forward/right priority and physically backtracks along parent edges. At the root, where no parent exists, the backward direction is considered last.
- `algorithms/directional_search.py`: shared direction-relative ordering, known-map BFS path planning, and local-frontier helpers.
- `experiments/single_agent_runner.py`: single-agent BFS/DFS coverage runner for A1/A2/A4/A5-style baselines; returns trajectory and coverage metrics in memory, but does not yet write named experiment-index records.
- `algorithms/frontier_exploration.py`: standalone global frontier-target policy remains a placeholder/future extension. The current BFS/DFS integrate the local frontier idea by prioritizing known-free undiscovered neighbors before backtracking/queue exhaustion.

Do not describe the fixed-action `scripted_demo` as Random Walk or as a research strategy. Strategies must only use their own `AgentObservation` and private state.

## 5. Test status at handoff

The V1.3 baseline added Random Walk. V1.4 adds direction-priority BFS/DFS tests, independent state checks, complete single-agent traversal checks on a 5x5 open map, and an eight-cell ring heading-sensitivity test. The current package was verified with 84 passing tests; re-run in the user's local `.venv` after merging.

## 6. Packaging and Git

- Keep the user's `.git/`, `.venv/`, and `.idea/` locally.
- Merge-ready ZIP packages exclude `.git/`, `.venv/`, `.idea/`, `__pycache__/`, `.pytest_cache/`, and generated raw simulation results.
- Preserve existing benchmark maps, fixed scenarios, source modules, tests, and documentation.
- After a coherent change, inspect `git status`, review the diff, stage intended files, and commit locally. Do not tell the user to Push unless they choose to configure a remote.


## 7. BFS/DFS experiment presets and caveats

- `configs/experiments/dfs_dual_left_right.json`: A left-priority DFS, B right-priority DFS.
- `configs/experiments/bfs_dual_left_right.json`: A left-priority BFS, B right-priority BFS.
- `configs/experiments/eight_cell_ring_*.json`: eight-cell ring cases for same-direction and opposite-heading starts.
- `docs/bfs_dfs.md`: formal implementation notes and limitations.

The existing `Simulator` is a dual-agent rendezvous engine. A1/A2/A4/A5 single-agent baselines can run through `experiments.single_agent_runner.run_single_agent_exploration`; named config/index persistence for those single-agent runs remains future work. The DFS `2(n-1)` bound applies only to one-agent complete traversal of a finite connected graph with parent backtracking; it is not a dual-agent rendezvous guarantee.

## V1.5 update: dynamic 2n limit and headless GIF export

- Standard experiment configs use `simulation.max_steps: "2n"`.
- `n` is the number of traversable cells in the common four-connected
  component of the two initial positions, calculated by the simulator.
- This ground-truth count is only used for simulator termination and is
  not included in agent observations. Disconnected starts terminate as
  `UNREACHABLE` at initialization.
- Fixed integer max_steps remains available for targeted unit tests.
- GIF export now creates a `FigureCanvasAgg` directly and does not
  initialize pyplot/Tk/Tcl; interactive live/replay still uses pyplot.
- The `2n` limit is an experimental time budget motivated by the stated
  Waiting-for-Mom bound, not a general guarantee for BFS/DFS/other policies.

## Latest update — V1.6 wall-follow-priority directional search

The directional DFS/BFS policies now use a straight-approach phase. Each
agent keeps its initial heading until a wall/boundary is observed on its
preferred hand side or the forward cell is blocked. On front-wall contact,
left-hand policies step right and right-hand policies step left when the
corresponding neighbor is known free. After contact, handed direction order
controls DFS branch selection/backtracking and BFS queue neighbor expansion.
BFS physical navigation to queued nodes remains shortest-path routing over
private known-free cells, so it is not a strict continuous wall-tracing path.
