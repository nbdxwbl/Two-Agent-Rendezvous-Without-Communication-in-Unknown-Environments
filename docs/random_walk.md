# Random Walk Baseline (V1.3)

## Purpose

Random Walk is the first implemented exploration baseline for the unknown-grid dual-agent rendezvous simulator. Each agent runs an independent policy instance and random-number generator.

## Decision rule

At each decision step, the policy reads only its own immutable `AgentObservation` and builds a candidate set from the four orthogonally adjacent cells:

- Include a neighbor only when the agent's private `known_map` marks it `FREE`.
- Do not include cells marked `OBSTACLE`, `BOUNDARY`, or `UNKNOWN`.
- Select uniformly at random from the candidate actions.
- If the candidate set is empty, return `WAIT`.

The policy is intentionally memoryless with respect to exploration preferences: it does not penalize previously visited cells, does not avoid immediate backtracking, and does not plan a route. The simulator still records the agent's private history for later algorithms and evaluation, but Random Walk does not use that history to bias its choices.

## Random seeds

`Simulator` resets Agent A's policy with `algorithm_seed` and Agent B's policy with `algorithm_seed + 1`. With a fixed seed and the same observations, each agent's action sequence is reproducible within the same software/runtime behavior. Set `algorithm_seed` to `null` for an unseeded run.

## Information boundary

The policy receives no `GridMap`, `Environment`, other-agent position, other-agent memory, or ground-truth map. It uses only `AgentObservation.known_map` and its private RNG.

## Configuration

In `configs/experiments/default_experiment.json`:

```json
"algorithms": {
  "agent_a": {"name": "random_walk"},
  "agent_b": {"name": "random_walk"}
}
```

The same algorithm can be assigned to both agents, or different algorithms can later be assigned independently. Random Walk currently has no tunable behavior parameters; its configuration records the fixed selection rule for reproducibility.

## Interpretation

This is a simple stochastic baseline, not a shortest-path algorithm. It may revisit cells frequently, wander away from the other agent, or spend many steps exploring. These are expected properties of the baseline and should be evaluated using repeated seeds and common fixed scenarios rather than a single run.
