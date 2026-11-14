# ExploreEdge 1.2 implementation and validation

## Scope

`explore_edge` remains a separate subclass of `Edge`. The predecessor bottom-right-fallback policy was retained as a separate historical baseline at that revision. This revision changes only `algorithms/explore_edge.py` and its dedicated tests/documentation/configuration. The inherited DFS stack, branch bookkeeping, BFS backtracking, CutDFS pruning/evacuation, and final Edge fallback are retained.

The information-gain rule introduced in ExploreEdge 1.0 was already removed in 1.1 and remains absent in 1.2.

## Corrected local rules

1. **Open-space continuation.** Continue the current heading while no known wall/boundary exists in the surrounding eight cells and the forward cell is not part of the previously explored FREE area. Side or diagonal proximity to old route cells alone does not interrupt straight travel. The four cardinal neighbors must still be confirmed FREE; unknown cells are not treated as open passages. Known diagonal walls still end open-space mode, preserving the rooms_16_48 step-41 regression.
2. **Explored-area boundary following.** The boundary is the accumulated previously known FREE-cell footprint, not `visited_cells` alone and not the ordered `trajectory`. The policy snapshots known FREE cells after each decision and uses the previous decision's snapshot during the next decision. This excludes the current five-cell observation from being mistaken for an old boundary. When the forward cell meets this old area, the policy prefers an unpruned candidate outside the old area that keeps the area on the configured hand side. Boundary mode continues while it can follow that area; at a corner it prefers straight/outside candidates before falling back to the original Edge order.

No newly-visible-cell count or information-gain score is calculated.

## Uploaded random_low_32 regression

The uploaded ExploreEdge 1.1 run used:

- map: `random_low_32.map` (32 x 32, 920 FREE cells)
- A start: `(10, 18)`, right-handed, initial heading UP
- B start: `(5, 27)`, left-handed, initial heading DOWN
- algorithm seed: `2028`
- map fingerprint: `cfefdb9f22244bad301851b30fdd38970fff062e79aea28fec81364f76437c75`

The uploaded 1.1 result completed in **383 steps** (`success_adjacent`). ExploreEdge 1.2 was run from the same scenario conditions and completed in **287 steps** (`success_adjacent`), with zero blocked moves for either agent. This is one paired scenario result, not a general performance guarantee.

The user's reported A straight-motion decision indices were checked directly against `AgentObservation.step`:

| Decision index | A position before action | Heading before action | Selected action | Result |
|---:|---|---|---|---|
| 20 | `(11, 19)` | DOWN | DOWN | straight |
| 22 | `(10, 20)` | LEFT | LEFT | straight |
| 29 | `(7, 16)` | UP | UP | straight |

`steps.jsonl` records the action on the following 1-based `record.step` (21, 23, and 30 respectively); `trajectory.csv` uses that record-step numbering. The test uses the decision index to avoid an off-by-one ambiguity.

## Previous rooms_16_48 regression retained

The earlier `rooms_16_48`, seed 2031 case was rerun:

- after decision round 41, B is at `(27, 33)` with heading RIGHT;
- B selects UP for round 42, as required by the known diagonal-wall condition;
- the full paired run completes in **84 steps** (`success_adjacent`), with zero blocked moves.

## Tests

- `tests/test_explore_edge.py`: **13 passed**, including the three reported straight-motion decision indices, side/diagonal route-contact handling, explored-area boundary selection using the previous known FREE footprint, the diagonal-wall regression, and the full rooms_16_48 run.
- Full project suite: **178 passed, 2 failed**. The two failures are pre-existing project failures, also documented against the earlier uploaded project:
  - `tests/test_audit_regressions.py::test_evacuation_excludes_old_pruning` (the fixture omits `known_state`, which the existing `CutDFS` observation wrapper calls).
  - `tests/test_cut_dfs_final.py::test_cut_dfs_is_registered_and_constructible_with_short_evacuation` (the assertion expects an older `post_pruning_evacuation` config label).

No files in `algorithms/edge.py`, `algorithms/cut_dfs.py`, `algorithms/dfs.py`, `algorithms/shortest_backtracking_dfs.py`, or the simulation engine were changed.
