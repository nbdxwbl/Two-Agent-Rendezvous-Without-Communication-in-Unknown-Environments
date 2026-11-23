"""Test helpers for deterministically exercising each sampled cardinal heading."""

_HEADING_SEEDS = {
    "left": 0,
    "right": 1,
    "up": 2,
    "down": 5,
}


def with_heading(policy, heading: str):
    """Reset a policy with a seed known to sample ``heading``."""
    policy.reset(seed=_HEADING_SEEDS[heading])
    assert policy.initial_heading.value == heading
    return policy
