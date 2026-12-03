# Formal Model Assumptions — Version 1.0

Project: Dual-Agent Rendezvous in Unknown Environments Without Communication

This document records the confirmed simulation rules. The simulator is the authoritative implementation of these assumptions.

## 1. Environment

- The environment is a static two-dimensional binary occupancy grid.
- Coordinates are `(x, y)`, with the origin at the top-left; `x` increases rightward and `y` increases downward.
- Ground-truth map values are `0` for traversable cells and `1` for obstacles.
- Movement and static connectivity use four-neighbor adjacency only.
- The environment owns a private read-only copy of the complete map. Strategy objects are never passed the environment or the ground-truth `GridMap`.

## 2. Agents and private memory

- There are two agents, A and B.
- Each agent maintains its own current position, known-cell map, visited-cell set, visit counts, trajectory, action history, and observation history.
- The two private memories are separate objects and are never merged.
- A strategy receives only an immutable, step-bounded `AgentObservation` for its own agent. Its collection fields are read-only views over append-only private histories; old views do not expose cells or visits learned later. A and B must be supplied as separate strategy instances so policy-local state cannot be shared. The observation contains that agent's position, known cells, visited cells, visit counts, own trajectory, and latest local observation.
- No opponent position, opponent memory, message channel, or full-map object is included in the strategy input.
- The simulator may inspect both positions for global rendezvous evaluation. This evaluation is not exposed to either strategy.

## 3. Local observation

- Observation consists of exactly five coordinates: the current cell and its up, right, down, and left neighbors.
- Diagonal cells are not observed.
- The center cell and in-bounds neighbors are classified as `FREE` or `OBSTACLE` using the ground-truth map.
- A sensed coordinate outside the map is classified as `OBSTACLE`, exactly like a physical wall. Policies receive no boundary cell state or boundary marker list.
- Sensed out-of-bounds coordinates are stored as ordinary OBSTACLE cells in private memory; no width, height or cell-type flag is attached to identify them as map limits.
- Initial observation occurs at step 0. A new observation is made after every joint action, including wait and blocked actions.
- Unknown coordinates remain absent from the known-cell map and are treated as `UNKNOWN` by consumers.

## 4. Actions and synchronous execution

The action set is `UP`, `DOWN`, `LEFT`, `RIGHT`, and `WAIT`.

For every time step:

1. Both strategies receive decision snapshots created from the same pre-step state.
2. Both actions are collected before either position is changed.
3. Both actions are checked against static map boundaries and obstacles.
4. Legal movements are applied atomically to produce the joint post-step state.
5. Both agents receive their new local observations and update their own memories.
6. Rendezvous and termination conditions are evaluated.

- A move into an obstacle is blocked; the agent remains in place and the action is recorded as `BLOCKED_OBSTACLE`.
- A move beyond the map boundary is blocked; the agent remains in place and the action is recorded as `BLOCKED_BOUNDARY`.
- `WAIT` leaves the agent in place and is recorded separately from a blocked action.
- Agents do not treat the other agent as a terrain obstacle. The simulator does not perform turn-based collision avoidance.
- If both agents legally move to the same free target cell, they occupy the same cell and rendezvous succeeds.
- After the joint transition, the final positions are checked. If one agent moves into a cell vacated by the other, the same-cell, orthogonal-adjacency, or unoccluded-diagonal rendezvous test is applied to the resulting positions.

## 5. Rendezvous and termination

Manhattan distance is used:

`d(A, B) = abs(x_A - x_B) + abs(y_A - y_B)`

- `d = 0`: `SUCCESS_SAME_CELL`.
- `d = 1`: `SUCCESS_ADJACENT`.
- `|dx| = |dy| = 1`: `SUCCESS_DIAGONAL` only when both orthogonal side cells are traversable; a wall in either side cell blocks diagonal rendezvous.
- Other position pairs are not rendezvoused.
- Initial valid same-cell, orthogonal, or unoccluded diagonal configurations succeed at step 0.
- Static reachability is checked using four-neighbor connectivity. If the two valid start cells are in different connected components, the run terminates immediately as `UNREACHABLE`.
- `max_steps` is a per-run, non-negative integer configuration. If the limit is reached without rendezvous, the run terminates as `TIMEOUT`.
- Terminal priority is rendezvous, then static unreachability, then timeout.

## 6. Run records and reproducibility

- A scenario stores reusable initial conditions; a run stores one actual execution of a scenario/policy pair.
- New experiment results are stored under algorithm pair, map ID, experiment name, and a unique timestamp-based run ID. A deterministic `condition_fingerprint` identifies scientific conditions; repeated executions are retained as separate runs and never overwrite prior results.
- The result folder contains experiment metadata, the exact configuration snapshot, a normalized map snapshot, step-by-step JSONL records, a trajectory CSV, and a final summary.
- `experiment_index.csv` and `experiment_index.json` are incrementally updated for retrieval and comparison.
- Step 0 is recorded so that initial observation and initial terminal states can be replayed.
- Completed-run playback is provided by the independent DualAgentViewer application, which reads the saved JSONL and map snapshot. It does not rerun strategies or modify results.
- Optional live debugging visualization may display the ground-truth map for the researcher. This visualization is not connected to strategy inputs.

## 7. Explicit implementation boundaries

- The simulation core exposes a common strategy interface. Implemented policies are original DFS, BFS, greedy frontier, Scheme-C shortest-backtracking DFS, strict cut DFS, Random Walk, fixed-action demo, stationary wait, and the full-information GOD oracle.
- The current simulator uses endpoint-based discrete rendezvous checks after each joint time step; it does not model continuous motion between cells.
- The current environment is static; moving obstacles and dynamic terrain are outside Version 1.0.

## Dynamic simulation step limit (V1.5)

The default dual-agent experiment step budget is `2n`, where `n` is the
number of traversable cells in the actual four-connected component
containing both initial positions. The simulator/environment computes this
from the ground-truth map solely for termination control. The value is
recorded in experiment metadata and is never passed to either agent policy
or included in `AgentObservation`.

If the two initial positions are in different components, the run is
terminated as `UNREACHABLE` during initialization; no shared component
size exists and the resolved step budget is recorded as zero. An explicit
integer `simulation.max_steps` remains available for controlled software
tests, but all standard experiment profiles use `"2n"`.

`2n` is adopted as the study's common experimental time budget motivated
by the stated Waiting-for-Mom bound. It is not asserted as a general
rendezvous guarantee for BFS, DFS, Random Walk, or arbitrary connected
mazes. One simulation step is one synchronous round in which both agents
may each attempt one edge movement; therefore the cap counts rounds, not
the sum of individual-agent moves.

## Rendezvous model update (V1.3)

Diagonal endpoint rendezvous is accepted only when both orthogonal side cells between the two agents are traversable. This is a strict no-corner-cutting rule. Diagonal cells are still not part of the five-cell local observation; the simulator performs the global terminal check without exposing the peer position or the check result to either policy.

`cut_dfs` maintains a private pruned-coordinate set. A four-connected exterior flood traverses unobserved space; every genuinely observed FREE or OBSTACLE cell blocks this topology test. Unobserved cells disconnected from the exterior are captured. Unvisited known-FREE cells with no outside-connected unknown neighbor are captured by the same zero-liberty rule. Trajectory loops, distance, visit count thresholds, and pruning labels themselves do not create enclosure barriers. Pruned known-FREE cells remain traversable for navigation.

`edge` inherits this exploration and pruning unchanged. After exploration returns WAIT, it floods the complement of the known-FREE graph (walls admit this separate perimeter flood), approaches its outer-face walk by BFS, and circulates with the selected hand. This perimeter flood has a different purpose from the CutDFS enclosure flood. Neither uses boundary markers or another agent's knowledge.

Map limits and interior walls are indistinguishable in policy observations. ExploreEdge therefore treats every known wall in its eight-neighborhood as ending open-space cruising; the former side/rear map-boundary exception is removed. Simulator-only BLOCKED_BOUNDARY diagnostics remain for physical movement accounting and are not in AgentObservation. Legacy observation records containing BOUNDARY or numeric 2 are normalized to OBSTACLE when deserialized.
