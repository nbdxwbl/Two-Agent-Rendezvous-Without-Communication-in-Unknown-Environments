# Go-style unified pruning (CutDFS 1.3)

This change completes only the Go-style pruning portion. It does not implement or alter Edge's future outer-perimeter flood-fill / route-locking fallback.

## Model

- The private cumulative observation footprint is every position in `known_cells` whose state is not `UNKNOWN`.
- For the pruning topology test, every genuinely observed position (`FREE` or `OBSTACLE`) blocks the exterior flood. This models the observed footprint as a closed boundary; it does not change physical passability.
- A one-cell padded box is placed around the observed footprint. Flood fill starts from the padded box boundary and traverses every non-visible position using four-neighbor connectivity.
- Non-visible cells inside the box that cannot be reached from this exterior flood are zero-liberty unknown territory and are captured.
- Known `FREE`, unvisited, not-yet-pruned cells are also captured when all four neighbors are either genuinely visible or part of the captured unknown territory. These are the known-free interior fringe with no adjacent exterior unknown opening.
- The unknown territory and safe known-free fringe are combined, then split into four-neighbor connected components. There are no separate trajectory-loop and route-plus-obstacle loop detectors.

## Liberty / no-liberty interpretation

A non-visible cell connected to the padded exterior is still an open liberty and prevents capture. A non-visible cell enclosed by the cumulative observed footprint has no exterior connection and is captured. A visible known-free cell is not captured merely because it is visible: it must be unvisited and have no adjacent exterior unknown opening.

The implementation uses the actual four-neighbor movement graph. A diagonal-only contact is not treated as a four-neighbor route connection.

## PRUNED versus physical state

`PRUNED` is an exploration label, not a physical obstacle:

- The observation proxy preserves `known_state()` exactly.
- `has_visited()` treats PRUNED positions as already handled so DFS cannot select them as new targets.
- `is_pruned()` lets frontier detection ignore PRUNED unknown neighbors.
- `known_free_cells` omits PRUNED cells from exploration-facing lists.
- BFS navigation continues to use the original observation, so known-FREE PRUNED cells remain valid transit cells. UNKNOWN PRUNED cells are never assumed to be FREE.

## Scan invalidation

The pruning scan signature is now `(len(visited_cells), known_map_version)`. Physical trajectory shape/length is not used for enclosure detection or scan invalidation.

## Diagnostics

CutDFS config now records:
- total and last pruned cell counts;
- total and last pruned UNKNOWN counts;
- total and last pruned known-FREE counts;
- last zero-liberty component count;
- the Go-style pruning rule and its information scope.

## Validation scope

`validation/test_go_pruning.py` contains synthetic tests for visual enclosure, wall-only enclosure, mixed boundaries, known-FREE fringe merging, open liberties, PRUNED labels not creating artificial closure, diagonal contacts, physical-state preservation, and pruning metrics/idempotence.

The uploaded `algorithms(5).zip` contains algorithm modules only. It does not contain the simulator, map implementation, or full project test suite, so full simulation integration and batch experiments must be run after these modules are placed back into the complete project.
