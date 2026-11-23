# Simulation Architecture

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
| `visualization/trajectory_visualizer.py` | Optional live debugging view | Export GIF or load completed histories |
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
          SimulationRecorder (streaming)
                    |
                    v
     Unique result folder + index update
```

## 3. Policy implementations

- `algorithms/dfs.py`: original left/right-priority online DFS with a parent stack.
- `algorithms/bfs.py`: left/right-priority online BFS with known-map shortest-path navigation.
- `algorithms/greedy_frontier.py` (`greedy`): nearest reachable known-frontier navigation; no DFS stack.
- `algorithms/info_frontier.py` (`info`): ranks reachable unvisited frontiers by adjacent UNKNOWN information gain divided by known-map travel cost, then falls back to remaining unvisited known-FREE cells.
- `algorithms/latency_frontier.py` (`lat`): bounded beam search over short frontier sequences, minimizing predicted first-arrival latency using only the private known-FREE map.
- `algorithms/shortest_backtracking_dfs.py` (`short_dfs`): Scheme-C shortest-path return to a pending ancestor, then nearest-frontier fallback.
- `algorithms/cut_dfs.py` (`cut_dfs`): `short_dfs` plus strict flood-fill pruning and a shortest known-map evacuation route to an unpruned exit before newly enclosed cells are masked.
- `algorithms/edge.py` (`edge`): the final `cut_dfs` policy plus shortest return to the nearest globally pending branch on the agent's private physical-free map. When exploration first returns `WAIT`, it uses BFS to reach the nearest reachable known-FREE cell adjacent to an explicitly observed `BOUNDARY` marker, then follows that outer boundary with the configured hand side. Opposite hand sides traverse the same simple perimeter in opposite directions (clockwise/counterclockwise from a common external view), without requiring compass directions. It never uses coordinate extrema, map dimensions, the true map, or the other agent's state; if no reachable observed boundary access exists, it waits rather than guessing.
- `algorithms/explore_edge.py` (`explore_edge`): a separate `edge` subclass. It keeps the current heading through open space until a known wall/boundary or a forward cell in the previously explored area is encountered. It then follows the boundary of the accumulated previously known FREE-cell footprint, not the physically visited route. Side/diagonal proximity to the old route alone does not force a turn. No information-gain ranking is used. It retains inherited `edge` BFS return, pruning, and perimeter fallback behavior.
- `algorithms/random_walk.py` (`random`): random selection among known-free neighbors.
- `algorithms/wait.py` (`wait`): stationary baseline.
- `algorithms/god_bfs.py` (`god`): centralized full-map oracle; this is an upper-bound reference, not a private-map policy.

All normal exploration policies receive only their own `AgentObservation`. The simulator creates two separate policy instances and collects both actions before either agent moves. Left/right result labels use uppercase suffixes such as `dfs_L__dfs_R`.

## 4. Observation isolation and snapshot performance

`AgentObservation` is a frozen public record. Its collection fields are read-only sequence/set views bounded by the observation step. The views reference append-only internal histories and filter by first-observed/first-visited step, so a policy retaining an older observation cannot see future cells or visits.

Built-in policies use:

- `known_state(position)` for O(1) known-cell lookup;
- `has_visited(position)` for O(1) historical-visit lookup;
- `known_map` only when a defensive full dictionary copy is explicitly required;
- a private unsorted known-map item iterator for set/mask construction where row-major ordering is unnecessary.

CutDFS maintains monotonic visible/FREE/unvisited caches from each five-cell observation. ExploreEdge incrementally advances its previous-known FREE footprint, and Away maintains row/column indexes for its lane counts. These caches do not widen the policy's information boundary.

Iterating the complete `known_cells`, `visited_cells`, `visit_counts`, or `trajectory` view materializes/sorts data lazily. This is a programming-level information boundary for project policies, not a security sandbox against arbitrary Python code.

## 5. Known-map path planning

`algorithms/directional_search.py` contains shared relative-direction, neighbor, frontier, and BFS path helpers. Paths for normal exploration policies traverse only cells already known to be `FREE` in that agent's private observation. New observations increment the private map version and invalidate affected path caches.

The greedy frontier policy chooses the nearest reachable known frontier. The Scheme-C DFS uses the same known-map BFS capability only after local DFS branches are exhausted; its active DFS stack remains the first target source.

## 6. Synchronous step contract

`Simulator.step()` performs one complete joint round:

1. Create both decision views from the same pre-step state.
2. Collect both actions before moving either agent.
3. Resolve both actions against the static map.
4. Apply both outcomes.
5. Update each agent's private observation and memory.
6. Evaluate rendezvous and termination.
7. Build/retain/stream a `StepRecord` when requested. In summary-only `run()` mode (`retain_history=False`, no recorder, no callback), the simulator skips the unused per-step record object; public `step()` still returns a record.

No policy receives the peer's position, peer memory, or the ground-truth map. Diagonal rendezvous is checked by the simulator only when both orthogonal side cells are traversable; this terminal check is not included in policy observations.

## 7. Result persistence

Each execution receives a unique run ID and is stored as:

`<root>/<algorithm-pair>/<map-id>/<experiment-name>/<run-id>/`

The actual A/B initial-heading pair remains available in run metadata and the index; it is not a directory level.

A repeated run is retained as another run, not overwritten. The run folder contains `experiment_metadata.json`, `config_snapshot.json`, `map_snapshot.map`, `steps.jsonl`, `trajectory.csv`, and `summary.json`. The JSON/CSV index is incrementally updated. `rebuild_index()` is reserved for manual moves/deletions or recovery after index damage.


## 8. Runtime performance safeguards

The optimized pruning and summary-only paths, their static-map assumptions, paired behavior checks, and 512×512 performance benchmarks are documented in [`performance_optimization.md`](performance_optimization.md). The normal recorder path and public single-step debugging contract remain unchanged.
