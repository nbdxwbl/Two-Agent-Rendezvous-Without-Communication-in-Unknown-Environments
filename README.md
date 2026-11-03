# 未知环境无通信双智能体汇合策略研究与仿真

This repository implements a reproducible two-agent rendezvous simulator on static, unknown 2-D grid maps. The confirmed V1.0 model uses four-direction movement, five-cell cross-shaped local observations, independently maintained private maps, synchronous joint actions, and same-cell/adjacent rendezvous.

## 1. Current implementation

- `maps/`: binary grid maps, Moving AI map loading/saving, random map generation, connectivity, and start-position validation.
- `maps/generated_map_manager.py`: generated maps are named by generation-condition fingerprints; identical conditions reuse/replace the same map file, while different conditions remain separate.
- `experiments/scenario_manager.py`: reusable fixed scenarios with map fingerprints and JSON/CSV indexes. The unified workflow uses deterministic condition-derived scenario keys instead of sequential `SCN_###` numbers. Legacy numbered scenarios remain readable.
- `simulation/`: agent state, private memory, local observations, movement, rendezvous, synchronous simulator, and step records.
- `simulation/recorder.py`: JSONL step history, trajectory CSV, summary JSON, and map snapshots.
- `experiments/run_manager.py`: named experiment folders and condition-based replacement. New results do not receive sequential `RUN_######` IDs.
- `visualization/trajectory_visualizer.py`: live monitor, saved-history replay, and GIF export.
- `algorithms/base_algorithm.py`: common strategy interface.
- `algorithms/random_walk.py`: uniform random-walk baseline.
- `algorithms/dfs.py`: left-/right-priority online DFS with a private parent stack and physical backtracking.
- `algorithms/bfs.py`: left-/right-priority online BFS with a private queue; it physically navigates to the queue head through known-free cells and replans each step.
- `algorithms/directional_search.py`: shared relative-heading, known-map path, and local-frontier helpers. The dedicated standalone `frontier_exploration.py` policy remains a later extension.
- `experiments/single_agent_runner.py`: runs one BFS/DFS policy for A1/A2/A4/A5-style coverage baselines and reports movement and coverage metrics; saved single-agent config/index integration remains future work.

## 2. Unified experiment configuration

Edit this file:

```text
configs/experiments/default_experiment.json
```

Run the experiment from the project root:

```powershell
python -m examples.run_experiment
```

Or specify another configuration:

```powershell
python -m examples.run_experiment --config configs/experiments/my_experiment.json
```

The JSON contains the experiment name, map source and parameters, start positions or start seed, A/B policy names and parameters, maximum steps, random seed, and visualization options. The runner registers `random_walk`, `bfs`, `dfs`, and the fixed-action `scripted_demo` test policy. BFS/DFS support `handedness` (`left` or `right`) and `initial_heading` (`up`, `right`, `down`, `left`).

## 3. Result naming and duplicate handling

New experiment results are stored as:

```text
results/raw/simulations/
├── experiment_index.json
├── experiment_index.csv
└── <experiment_name>/
    └── <condition_fingerprint>/
        ├── experiment_metadata.json
        ├── map_snapshot.map
        ├── steps.jsonl
        ├── trajectory.csv
        ├── summary.json
        └── animation.gif
```

The experiment name is the primary search key. The condition fingerprint is calculated from the scientific conditions: map identity/content, initial positions and scenario, algorithms and their parameters, random seeds, maximum steps, and model assumptions.

- Same experiment name + exactly the same conditions: the old result folder is replaced, so duplicate output is not accumulated.
- Same experiment name + different conditions: a separate fingerprint folder is retained.
- Same generated-map name + exactly the same generation parameters: the same `.map` and sidecar `.json` are rewritten.
- Different generated-map parameters: a different deterministic map filename is used.

Use `SimulationRunManager.find_experiments("experiment_name")` or open `experiment_index.csv` to browse results. If one experiment name has multiple condition sets, use the `condition_fingerprint` column to select one for replay.

Old `RUN_######` result folders and `SCN_###` scenario files are not automatically deleted. The new code can still read legacy run records where applicable.

## 4. Confirmed model rules

- Movement: up, down, left, right, or wait.
- Observation: current cell plus up/right/down/left; no diagonal observations.
- Obstacles and map boundaries are directly observable in the five-cell view.
- Each agent owns its own known map, visit history, and trajectory.
- Both strategies decide from the same pre-step snapshot; both actions are collected before either move is applied.
- Obstacle and boundary moves are blocked and recorded separately.
- Same-cell and orthogonally adjacent final positions both count as rendezvous.
- Different four-connected start components terminate as `UNREACHABLE`; the per-experiment `max_steps` limit terminates as `TIMEOUT`.

See `docs/model_assumptions.md` and `docs/architecture.md` for the full specification.

## 5. Replay and visualization

Edit `EXPERIMENT_NAME` in `examples/replay_simulation.py`, then run:

```powershell
python -m examples.replay_simulation
```

If that experiment name has multiple condition sets, also set `CONDITION_FINGERPRINT` using the value from `experiment_index.csv`.

Visualization modes in the JSON config:

- `live`: live animation during execution;
- `step`: press Enter to advance one joint time step;
- `headless`: run without a live window;
- `gif`: run headlessly and export a GIF.

## 6. Strategy interface

A strategy implements:

```python
from algorithms.base_algorithm import BaseAlgorithm
from simulation.records import Action, AgentObservation

class MyStrategy(BaseAlgorithm):
    name = "my_strategy"

    def select_action(self, observation: AgentObservation) -> Action:
        # Use only this agent's private observation and memory.
        return Action.WAIT
```

The strategy receives no `Environment`, full `GridMap`, peer position, or peer memory.

## 7. Tests and dependencies

```powershell
python -m pytest -q
```

Install dependencies from `requirements.txt`. Pillow is used for GIF export. Interactive live display depends on a Matplotlib GUI backend supported by the local Python/PyCharm installation.

## 8. BFS/DFS strategy presets

- `configs/experiments/dfs_dual_left_right.json`: dual-agent left-priority DFS for A and right-priority DFS for B.
- `configs/experiments/bfs_dual_left_right.json`: dual-agent left-priority BFS for A and right-priority BFS for B.
- `configs/experiments/eight_cell_ring_*.json`: fixed eight-cell ring tests for same-direction and opposite-heading initialization.

Run a preset with `python -m examples.run_experiment --config <path>`. The current `Simulator` is dual-agent. Single-agent groups A1/A2/A4/A5 can be executed through `run_single_agent_exploration`; their named config/index persistence is not yet integrated.

The DFS `2(n-1)` movement bound is for one agent completely traversing a finite connected graph and returning along its DFS tree. It is not a dual-agent rendezvous bound. BFS uses a queue for exploration order and a separate known-map BFS path planner for physical movement; queue expansions are not movement steps.

### Dynamic step budget

Standard experiment configurations set `simulation.max_steps` to `"2n"`.
The simulator resolves `n` as the number of free cells in the shared
four-connected component of the two start positions and uses `2*n`
synchronous rounds. This ground-truth count is used only by the simulator
for termination and is not exposed to either agent. An integer may still
be supplied for targeted tests. The `2n` budget is an experimental cutoff
inspired by the stated Waiting-for-Mom bound, not a proven guarantee for
all implemented strategies.

## V1.6 — Straight approach and wall-follow-priority BFS/DFS

- Both directional policies continue along `initial_heading` until a wall is
  detected on the preferred hand side or the forward cell is blocked.
- On first front-wall contact, left-hand policies step right and right-hand
  policies step left when that neighbor is known free, placing the continuous
  front wall on the corresponding hand side.
- DFS applies handed wall-side priority to unexplored local branches and keeps
  explicit parent backtracking. BFS applies handed priority to queue expansion;
  its physical route to a queued node remains a shortest path on the known map.
- Algorithms still receive only each agent's private `AgentObservation`.
