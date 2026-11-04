# &#23454;&#39564;&#37197;&#32622;&#20013;&#25991;&#35828;&#26126; (Chinese Parameter Guide)

JSON &#25991;&#20214;&#19981;&#25903;&#25345;&#27880;&#37322;&#12290;&#20026;&#20445;&#25345;&#37197;&#32622;&#21487;&#30452;&#25509;&#21152;&#36733;&#65292;&#26412;&#39029;&#38754;&#25353;&#37197;&#32622;&#21306;&#22359;&#35299;&#37322;&#21442;&#25968;&#12290; All experiment profiles use the same schema.

## &#23454;&#39564;&#21517;&#31216; — `experiment_name`

&#29992;&#20110;&#26631;&#35760;&#23454;&#39564;&#32452;&#12290;&#21516;&#19968;&#31867;&#23454;&#39564;&#24314;&#35758;&#20351;&#29992;&#30456;&#21516;&#21517;&#31216;&#12290; Every execution still receives a unique run ID and does not overwrite previous runs.

## &#22320;&#22270; — `map`

- `source`: choose `movingai`, `simple_test`, or `generated`.
- `category` and `map_name`: identify a benchmark map under the original `maps/` folder.
- `width`, `height`, `obstacle_ratio`, `seed`: define a generated map.
- `ensure_connected`, `connectivity`, `min_free_cells`, `max_attempts`: constrain generated-map connectivity and retry behavior.

## &#22330;&#26223; — `scenario`

- `start_seed`: fixed seed for reproducible start sampling. Set to `null` for a fresh random sample each run.
- `agent_a_start` and `agent_b_start`: optional manual `[x, y]` coordinates. Set both or leave both `null`.
- `require_distinct_starts`: require A and B to start at different cells.
- `require_same_component`: require both starts to be in one connected free-cell component.
- `connectivity`: the current model supports `4` only.

## &#26234;&#33021;&#20307;&#31639;&#27861; — `algorithms`

Set `agent_a` and `agent_b` independently. Supported policies are `dfs`, `bfs`, `random_walk`, and the `scripted_demo` smoke-test policy. BFS/DFS support `handedness` (`left` or `right`) and `initial_heading` (`up`, `right`, `down`, or `left`).

## &#20223;&#30495; — `simulation`

- `max_steps`: `2n` means twice the number of free cells in the shared four-connected component; an integer sets a fixed limit.
- `algorithm_seed`: reproducible policy seed. Agent B receives the next integer seed. Use `null` for unseeded policies.

## &#21487;&#35270;&#21270; — `visualization`

- `headless`: recommended for normal experiments and fastest execution.
- `live`: optional live debug window.
- `step`: pause for manual step-by-step debugging.
- GIF export has been removed; use the independent DualAgentViewer for completed runs.

## &#35760;&#24405; — `recording`

`flush_every_steps` controls how many step records are buffered before flushing JSONL/CSV files. Smaller values improve recovery after interruption; larger values reduce disk I/O.

## &#36755;&#20986; — `output`

`root_dir` selects the result root. The default is `results/experiments`, relative to the project root. See `README.md` for the full directory layout and launch commands.
