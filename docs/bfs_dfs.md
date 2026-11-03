# Straight-approach and wall-follow-priority BFS/DFS (V1.1)

## Shared information boundary

Each policy receives only its own immutable `AgentObservation`: its current
position, private known-cell map, visited positions and local observation.
Neither policy receives the true `GridMap`, `Environment`, or the other
agent's state. A and B must be constructed as separate policy instances.

The local exploration frontier is a known-FREE, not-yet-discovered adjacent
cell. Unknown cells are never entered directly. The policies first choose
from these unexplored local frontier cells and only backtrack when no such
neighbor remains. The exact relative direction order is preserved. At the DFS
root, where no parent exists, the backward direction is the fourth candidate.

## Straight approach and wall contact

Each policy begins in an approach phase. It keeps its configured initial
heading and moves straight while the forward cell is known FREE and has not
already been encountered during this approach. The approach ends when either
(a) a wall/boundary is observed on the preferred hand side, or (b) the forward
cell is an obstacle/boundary. If the front is blocked and the preferred
hand-side cell is free, the policy steps around the front wall: a left-hand
policy moves right, placing the continuous front wall on its left; a
right-hand policy moves left, placing the wall on its right. If the preferred
hand-side wall is already present, no alignment move is needed. A repeated
known cell also ends the straight phase to avoid looping forever in a cycle.

Heading is maintained inside each policy and initialized by the experiment
configuration (`initial_heading`: `up`, `right`, `down`, or `left`). The
chosen movement direction becomes the policy's next heading. The environment
still uses cardinal move actions; no turn-in-place action is added.

After contact, handedness determines local search order:

- Left-handed: left > forward > right > back.
- Right-handed: right > forward > left > back.

DFS considers unvisited known-free branches in that order. If none is
available, it moves along the recorded parent edge (backtracking). This is a
wall-following-guided DFS with explicit memory, not a memoryless wall follower.
BFS enqueues neighbors in the same handed order. Its physical movement to the
queue head remains a shortest path through known-free cells, so the BFS
trajectory is not guaranteed to hug the wall continuously between queue
nodes. This distinction preserves the BFS queue semantics and prevents
claiming that BFS is a pure wall-following algorithm.

## DFS execution

`DepthFirstExplorationPolicy` maintains a private stack, discovered set and
parent map. A newly selected child is marked discovered and its parent is
recorded. When no unvisited known-free neighbor remains, the policy moves to
the stack parent. It completes when it returns to the root and no unexplored
known-free branch remains. Under a finite static connected grid, complete
local observations and successful movement, the standard DFS tree traversal
uses at most `2 * (n - 1)` movement edges to visit all n cells and return to
the root. This is a single-agent full-traversal bound, not a dual-agent
rendezvous bound; rendezvous can terminate earlier.

## BFS execution

`BreadthFirstExplorationPolicy` maintains a private FIFO queue, discovered
set, expanded set and parent map. A queued node is expanded only when the
physical agent reaches it. The neighbors are enqueued in the relative
L-F-R-B or R-F-L-B order. The policy then computes a shortest path from its
current position to the queue head using BFS over currently known-FREE cells,
executes only the first edge, and replans at the next time step. The search
queue is not the movement trajectory. This online physical realization can
include revisits and detours between queued nodes; queue operations are not
counted as movement steps.

## Experiment configuration

Dual left/right DFS example:

```json
"algorithms": {
  "agent_a": {"name": "dfs", "handedness": "left", "initial_heading": "up"},
  "agent_b": {"name": "dfs", "handedness": "right", "initial_heading": "up"}
}
```

Dual left/right BFS uses `"name": "bfs"` with the same handedness and heading
fields. Convenience names `dfs_left`, `dfs_right`, `bfs_left`, and `bfs_right`
are also accepted. See `configs/experiments/dfs_dual_left_right.json` and
`bfs_dual_left_right.json`.

## Scope and caveats

- The policies are online strategies under the current five-cell cross-shaped
  observation model, not offline searches over the hidden full map.
- A1/A2/A4/A5 single-agent benchmark groups can use
  `experiments.single_agent_runner.run_single_agent_exploration`, which runs
  one policy with the same private observation and movement rules and reports
  coverage/movement metrics. It currently returns an in-memory result; named
  config/index persistence for single-agent runs is a later integration task.
  The main `Simulator` remains specifically a dual-agent rendezvous simulator.
- The current simulator treats same-cell and Manhattan-adjacent positions
  as rendezvous. Since adjacent agents are already terminal under that rule,
  an additional edge-swap collision event is redundant unless the rendezvous
  model is later changed to remove adjacent-contact success.
- The DFS `2(n-1)` guarantee applies to complete traversal of one finite
  connected component by one agent, with reliable observations and parent
  backtracking. It does not guarantee that two agents meet, nor does it apply
  to arbitrary BFS physical traversal.

## Experimental time budget

Standard dual-agent experiment profiles now use a dynamic maximum of `2n`
synchronous rounds, where `n` is the size of the true four-connected free
component containing both starts. This is computed by the simulator for
termination only and is not exposed to either strategy. This cap is
motivated by the supplied Waiting-for-Mom bound; it must not be presented
as a general BFS/DFS rendezvous guarantee.
