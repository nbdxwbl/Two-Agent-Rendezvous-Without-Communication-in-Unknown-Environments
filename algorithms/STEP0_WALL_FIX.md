# Step-0 cardinal-wall detection fix

This archive replaces the contents of the project's `algorithms/` package.

## Behavior

- At decision step 0, inspect the four observable cardinal neighbors of the current cell.
- A known `OBSTACLE` in any of those four cells ends the initial straight-ahead approach immediately.
- Unknown cells and diagonal cells are not treated as walls.
- Existing front-wall and configured hand-side alignment remains unchanged.
- A rear or opposite-side wall switches to the normal handedness-ordered legal frontier choice.
- If no cardinal wall is visible at step 0, the original straight-ahead approach remains unchanged.
- The new rule is step-0-only; later wall encounters retain their existing behavior.

## Shared implementation

`directional_search.py` provides `has_observed_cardinal_wall`.
`dfs.py` applies the check before the forward-cell branch, so it is inherited by:

- `dfs`
- `short_dfs`
- `cut_dfs`
- `edge`
- `explore_edge`
- `away`

`bfs.py` implements the same rule in its independent queue/navigation loop.

## Installation

1. Back up the existing `algorithms/` directory.
2. Remove the old `algorithms/__pycache__/` directory, if present.
3. Extract this archive into the existing project `algorithms/` directory so its Python files replace the old package files.

This archive intentionally excludes `.pyc` and `__pycache__` files to prevent stale bytecode from masking source updates.
