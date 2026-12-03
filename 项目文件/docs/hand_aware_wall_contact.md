# Hand-aware wall-contact and safe-turn rule

## Scope

The left/right-priority DFS family shares the local wall-turn decision through `DepthFirstExplorationPolicy`:

- `dfs`
- `short_dfs`
- `cut_dfs`
- `edge`
- `explore_edge`
- `away`

The policies retain their own search, backtracking, pruning, open-space, weighted-route, and perimeter-cruise mechanisms. This update changes only the choice of a local exploration move when a front wall blocks the current heading and the preferred alignment move is not available. `bfs` is intentionally not modified.

## Wall trigger semantics

The shared `wall_contact_decision` helper checks the cell directly ahead and the cell directly on the configured hand side. A left-hand policy uses its LEFT side; a right-hand policy uses its RIGHT side. Opposite-side, rear, and diagonal cells do not independently request wall alignment.

`ExploreEdge` adds its existing 8-neighbor open-space gate. It excludes the complete half-plane opposite the configured wall-following hand:

- the direct orthogonal cell on the opposite side;
- the forward-opposite diagonal;
- the rear-opposite diagonal.

The forward/rear cells, configured hand-side cell, and both configured-hand-side diagonals retain their original gate behavior. This gate decides whether to delegate to the inherited Edge/DFS decision; it does not itself force a turn.

## Front-wall and corner handling

When the forward cell is a known obstacle, it is never selected as a movement candidate. The DFS-family local turn selection follows this order:

1. Use the configured wall-following alignment direction if it is a known-FREE, undiscovered frontier.
2. If that alignment is blocked, visited, or already discovered, try the legal left/right frontier directions in the active handedness order (`L` before `R` for left priority; `R` before `L` for right priority).
3. If neither lateral direction is a new frontier, use a known-FREE backward frontier if one exists.
4. If no new local frontier exists, leave the local chooser and use the inherited algorithm-specific backtracking/fallback: DFS parent return, shortest known-map route, pruning evacuation, or Edge perimeter fallback.

Thus, ignoring an opposite-side wall as a *trigger* does not make that cell traversable. It is still excluded as a physical obstacle. At the same time, an opposite-side wall alone cannot suppress an otherwise known-FREE forward move.

A wall on the configured hand side with an open forward cell does not force a turn: the candidate filter removes the blocked side cell, and the original relative direction order can continue straight. At a front-wall corner, the agent chooses another actually available turn or returns through its inherited backtracking mechanism; it does not repeatedly issue a blocked move.

## Algorithm-specific behavior retained

- `short_dfs` continues to select pending branches/frontiers and navigate by BFS over known-FREE cells.
- `cut_dfs` retains its pruning and evacuation logic.
- `edge` retains its exterior-face perimeter fallback.
- `explore_edge` retains its open-space straight rule and explored-footprint boundary following.
- `away` retains its side-row comparison, dynamic handedness flip on an opposite turn override, weighted Dijkstra backtracking, and configured-hand restoration for final perimeter cruise.

The safe-turn helper uses the policy's current handedness. For Away, this is the dynamically active handedness during exploration; its existing perimeter fallback still restores the configured default before cruise.

## Regression coverage

`tests/test_dfs_family_wall_turning.py` checks all six DFS-derived policies with both handedness values. It covers front-wall corners where only one lateral turn is legal, cases where the backward frontier is the only new exit, hand-side walls with a clear forward cell, and opposite-side orthogonal/diagonal walls that must not interrupt the initial straight approach. Existing ExploreEdge/Away tests continue to cover the delayed opposite-wall-to-rear-diagonal trigger and their algorithm-specific mechanisms.
