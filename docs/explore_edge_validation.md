# ExploreEdge 2.0 implementation and validation

## Scope

`explore_edge` is a separate policy derived from `Edge`. It preserves the existing ExploreEdge local rules while inheriting the new observed-outer-boundary fallback. The original DFS stack, pending-branch return, CutDFS pruning/evacuation, and known-map BFS navigation are retained.

## Fallback behavior

When ordinary exploration first returns `WAIT`, `Edge` performs a BFS over the agent's private known-FREE graph and chooses the nearest reachable FREE cell that is cardinally adjacent to a `BOUNDARY` marker actually present in that agent's observations. It follows the shortest known-map route to that cell, then keeps the observed outer wall on the configured hand side. On a simple continuous traversable perimeter, left- and right-handed policies travel in opposite directions.

The fallback does not use map width/height, coordinate extrema, the ground-truth map, or the other agent's state. It does not treat arbitrary internal obstacles as proof of the map perimeter. If no reachable observed boundary access cell exists, it waits rather than guessing. If obstacles disconnect the accessible perimeter, opposite hand-following alone does not guarantee rendezvous.

## ExploreEdge local rules

1. **Open-space continuation.** Continue the current heading while the forward cell is known FREE and is not part of the previously explored footprint. Known physical obstacles and the forward-facing map-boundary conditions retain the ExploreEdge local detection behavior.
2. **Explored-area boundary following.** When the forward direction meets previously explored space, follow the accumulated previously known FREE-cell footprint on the configured hand side, not the ordered movement trajectory. Stale boundary-following state is cleared when the forward and hand-side contacts are both absent.

No information-gain ranking is used. When neither local rule determines a move, the original left/right DFS candidate order is retained. Once ordinary exploration completes, the inherited `Edge` perimeter fallback takes over.

## Verification

- `Edge` uses only `AgentObservation.known_state`, `known_cells`, and known-FREE BFS. It has no access to `Environment`, `GridMap`, map dimensions, or peer state.
- Unit tests cover shortest BFS approach to the nearest observed boundary access, opposite hand directions on a rectangular perimeter, turning around an outer boundary corner, and safe waiting when no observed boundary access exists.
- `ExploreEdge` tests cover algorithm registration, configuration loading, open-space continuation, explored-area boundary following, and the prior local-decision regressions.

The outer-perimeter rendezvous claim is conditional: both agents must reach the same simple, continuous, traversable outer loop and move synchronously in opposite directions. This is not a universal guarantee for maps whose outer access is blocked or whose accessible perimeter is disconnected.
