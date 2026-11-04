# Simulation Architecture — Optimized Core

## 1. Module responsibilities

| Module | Responsibility | Must not do |
|---|---|---|
| `maps/` | Load, generate, validate, and represent the ground-truth grid | Decide agent actions |
| `simulation/agent.py` | Store one agent's position and private memory | Read peer state |
| `simulation/snapshots.py` | Provide immutable step-bounded views over append-only private memory | Expose future observations |
| `simulation/environment.py` | Produce the five-cell local observation | Pass the full map to policies |
| `simulation/movement.py` | Resolve actions against static obstacles and boundaries | Choose policy actions |
| `simulation/rendezvous.py` | Evaluate rendezvous and terminal status | Move agents |
| `simulation/simulator.py` | Collect joint actions, execute transitions, update observations, and terminate | Contain strategy-specific search logic |
| `simulation/recorder.py` | Stream JSONL/CSV and write summary/map/config snapshots | Build animation frames |
| `experiments/experiment_config.py` | Load and validate experiment JSON | Execute the simulation |
| `experiments/scenario_manager.py` | Store reusable map/start conditions | Store individual run histories |
| `experiments/run_manager.py` | Store unique run folders and maintain the experiment index | Overwrite an earlier run |
| `visualization/trajectory_visualizer.py` | Optional live debugging view only | Export GIF or load completed histories |
| `algorithms/` | Implement policies using only `AgentObservation` | Access environment or peer state |

## 2. Runtime data flow

```text
Experiment JSON
      |
      v
Map loader/generator + reusable Scenario
      |
      v
Simulator (private ground-truth map copy)
      |
      +---------------------------+
      |                           |
      v                           v
Agent A private memory       Agent B private memory
      |                           |
      v                           v
Step-bounded snapshot        Step-bounded snapshot
      |                           |
      v                           v
Policy A selects action      Policy B selects action
      +-------------+-------------+
                    |
                    v
          Joint synchronous transition
                    |
                    v
         New private observations
                    |
                    v
         Rendezvous/termination check
                    |
                    v
          StepRecord (one step)
                    |
                    v
       SimulationRecorder (streaming)
                    |
                    v
     Unique result folder + index update
```

## 3. Observation isolation and snapshot performance

`AgentObservation` is a frozen public record. Its collection fields are read-only sequence/set views bounded by the observation step. The views reference append-only internal histories and filter by first-observed/first-visited step, so a policy retaining an older observation cannot see future cells or visits.

Built-in policies use:

- `known_state(position)` for O(1) known-cell lookup;
- `has_visited(position)` for O(1) historical-visit lookup;
- `known_map` only when a defensive full dictionary copy is explicitly required.

Iterating the complete `known_cells`, `visited_cells`, `visit_counts`, or `trajectory` view materializes/sorts data lazily. The simulator does not do this on every step.

This is a programming-level information boundary for project policies, not a security sandbox against arbitrary Python code.

## 4. Synchronous step contract

`Simulator.step()` performs one complete joint round:

1. Create both decision views from the same pre-step state.
2. Collect both actions before moving either agent.
3. Resolve both actions against the static map.
4. Apply both outcomes.
5. Update each agent's private observation and memory.
6. Evaluate rendezvous and termination.
7. Stream the resulting `StepRecord` to the recorder.

No policy receives the peer's position, peer memory, or the ground-truth map.

## 5. BFS navigation cache

BFS uses a reverse-BFS distance field from the current queue target. The field is cached while the target and private-map version remain unchanged. Each next movement chooses the first direction-priority neighbor whose distance decreases by one. When new cells are observed, the private-map version changes and the cache is discarded. This preserves shortest-path navigation and the configured direction-priority tie rule while avoiding repeated full path searches on an unchanged known map.

## 6. Result persistence

Each execution receives a unique run ID and is stored as:

`<root>/<algorithm-pair>/<map-id>/<experiment-name>/<run-id>/`

A repeated run with identical scientific conditions is retained as another run, not overwritten. The JSON/CSV index is incrementally updated at run creation and completion. `rebuild_index()` is reserved for manual moves/deletions or recovery after index damage.

The run folder contains `experiment_metadata.json`, `config_snapshot.json`, `map_snapshot.map`, `steps.jsonl`, `trajectory.csv`, and `summary.json`. The step JSONL schema remains compatible with DualAgentViewer.
