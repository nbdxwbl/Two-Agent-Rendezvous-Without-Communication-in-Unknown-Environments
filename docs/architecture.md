# Simulation Architecture — Version 1.1

## 1. Main component responsibilities

| Component | Responsibility | Must not do |
|---|---|---|
| `maps/` | Load, generate, validate, and represent the ground-truth grid | Decide agent actions |
| `maps/generated_map_manager.py` | Store generated maps by generation-condition fingerprint | Use sequential map numbers |
| `simulation/agent.py` | Store one agent's position and private memory | Read the peer's state |
| `simulation/environment.py` | Own the real map and produce controlled five-cell observations | Pass the full map to strategies |
| `simulation/movement.py` | Resolve actions against static obstacles and boundaries | Choose strategy actions |
| `simulation/rendezvous.py` | Evaluate rendezvous, reachability, and terminal status | Change agent positions |
| `simulation/simulator.py` | Collect joint decisions, execute transitions, update observations, and control termination | Put strategy-specific search logic in the engine |
| `simulation/recorder.py` | Persist step records, trajectory, summary, and map snapshot | Re-run strategies during replay |
| `experiments/experiment_config.py` | Load and validate the unified JSON configuration | Execute the simulation |
| `experiments/run_manager.py` | Store results by experiment name and condition fingerprint; index, search, and load | Assign sequential RUN IDs |
| `visualization/trajectory_visualizer.py` | Live display, history replay, and GIF export | Feed ground-truth data into strategies |
| `algorithms/base_algorithm.py` | Define the shared `select_action(observation)` contract | Expose environment or opponent state |

## 2. Runtime data flow

```text
Experiment JSON configuration
        |
        v
Map loader/generator + fixed Scenario
        |
        v
Ground-truth GridMap -> Environment.observe(position)
        |                                  |
        v                                  v
Agent A private memory              Agent B private memory
        |                                  |
        v                                  v
AgentObservation A                   AgentObservation B
        |                                  |
        v                                  v
Strategy A selects action             Strategy B selects action
        \                                  /
         \                                /
          v                              v
             Simulator collects both actions
                          |
                          v
              Movement resolves joint action
                          |
                          v
              Both agents update their state
                          |
                          v
              Environment returns new local views
                          |
                          v
              Rendezvous / termination evaluation
                          |
             +------------+-------------+
             |                          |
             v                          v
       StepRecord                 Visualization callback
             |
             v
       SimulationRecorder
             |
             v
  <experiment_name>/<condition_fingerprint>/
```

## 3. Strategy isolation boundary

The simulator calls `select_action(AgentObservation)` for each policy. `AgentObservation` is a frozen data class made from tuples and immutable observation records. Its `known_map` property returns a defensive dictionary copy. The strategy receives no `Environment`, `GridMap`, peer `Agent`, or peer observation reference. The simulator also requires separate strategy instances for A and B, preventing accidental sharing of policy-local memory.

This is an architectural information boundary for project strategies, not a security sandbox against deliberately malicious Python code or arbitrary imports.

## 4. Synchronous step contract

`Simulator.step()` performs one complete joint time step. Both decision views are created before either policy is called. Both actions are collected before movement resolution. The movement engine calculates both outcomes from the same pre-step positions; the simulator then applies both outcomes and evaluates the resulting joint state.

`initialize()` creates step 0 and the initial observations. Calling `step()` manually supports single-step debugging. `run(on_step=callback)` executes until terminal status and invokes the callback with `(simulator, step_record)` for live visualization.

## 5. Experiment identity and persistence

An experiment result is identified by:

1. a human-readable `experiment_name`; and
2. a SHA-256 `condition_fingerprint` computed from scientific conditions.

The fingerprint includes model version and assumptions, map source/ID/content fingerprint, scenario and initial positions, both algorithm names/configurations, algorithm seeds, and maximum steps. Visualization speed and window mode are presentation settings and do not change scientific identity.

Same name + same fingerprint replaces the previous result directory. Same name + different fingerprint is retained as another result variant. No sequential `RUN_######` number is created.

Each result directory contains `experiment_metadata.json`, `map_snapshot.map`, `steps.jsonl`, `trajectory.csv`, `summary.json`, and optional `animation.gif`. The root maintains `experiment_index.json` and `experiment_index.csv`.

Legacy `run_metadata.json` folders remain discoverable and are not deleted automatically.
