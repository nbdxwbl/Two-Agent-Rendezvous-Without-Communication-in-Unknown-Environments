# Random Walk Baseline

Random Walk is a stochastic exploration baseline. Each agent uses an independent policy instance and random-number generator.

At each decision step, the policy examines the four orthogonally adjacent cells in its own private observation. It includes only cells marked `FREE`, selects uniformly at random, and returns `WAIT` if no known-free neighbor exists.

The policy does not penalize revisits, avoid immediate backtracking, or plan a route. This is intentional baseline behavior. The simulator still records private visit history for later analysis.

The simulator resets Agent A's policy with `algorithm_seed` and Agent B's policy with `algorithm_seed + 1`. A fixed seed gives reproducible independent streams. Set the seed to `null` for an unseeded run.

Configuration:

```json
"algorithms": {
  "agent_a": {"name": "random_walk"},
  "agent_b": {"name": "random_walk"}
}
```
