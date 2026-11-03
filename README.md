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
- `algorithms/random_walk.py`: implemented uniform random-walk baseline. It samples from the agent's known-free orthogonal neighbors; revisits are allowed, and it waits only when no known-free neighbor exists. BFS/DFS/Frontier remain unimplemented.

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

The JSON contains the experiment name, map source and parameters, start positions or start seed, A/B policy names and parameters, maximum steps, random seed, and visualization options. The runner currently registers `random_walk` and the fixed-action `scripted_demo` test policy. BFS/DFS/Frontier are not implemented yet.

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
