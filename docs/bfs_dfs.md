# BFS and DFS Exploration Policies

## Shared information boundary

Each policy receives only its own `AgentObservation`: current position, private known-cell state, visit history, and local observation. Neither policy receives the true `GridMap`, `Environment`, or the other agent's state. A and B must be constructed as separate policy instances.

The local exploration frontier is a known-FREE, not-yet-discovered adjacent cell. Unknown cells are never entered directly. The exact relative direction order is preserved.

## Straight approach and wall contact

Each policy begins in an approach phase and maintains its configured initial heading. It continues straight while the forward cell is known FREE and has not already been encountered during this approach. The approach ends when a wall/boundary is observed on the preferred hand side, or when the forward cell is blocked. If the front is blocked and the preferred hand-side cell is free, the policy steps around the front wall to place it on the preferred side. A repeated known cell ends the straight phase to avoid looping.

After contact, handedness determines local search order:

- Left-handed: left > forward > right > back.
- Right-handed: right > forward > left > back.

## DFS

DFS maintains a private stack, discovered set, and parent map. It explores unvisited known-free branches in the configured order and backtracks along the parent edge when no local branch remains. Physical visit history is queried through `observation.has_visited()` without copying the full visited set.

## BFS

BFS maintains a private FIFO frontier queue. It enqueues known-free neighbors in the configured order and physically navigates to the queue head through already-known FREE cells.

Navigation uses a reverse-BFS distance field from the queue target. The first direction-priority neighbor that decreases the exact distance is selected. The distance field is cached while the queue target and private known-map version are unchanged. Newly observed cells invalidate the cache because they may create a shorter route. This is equivalent to replanning against the current known map while avoiding repeated searches when the map has not changed.

BFS queue expansion and physical movement are separate: the trajectory between queued nodes is a shortest path through known-free cells and is not guaranteed to hug the wall continuously.

## Configuration

Both policies accept:

- `handedness`: `left` or `right`;
- `initial_heading`: `up`, `right`, `down`, or `left`.

These values are recorded in each run's algorithm configuration and condition fingerprint.
