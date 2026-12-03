"""Atomic synchronous movement and action-blocking rules."""

from __future__ import annotations

from maps.base_map import Position
from simulation.environment import Environment
from simulation.records import Action, ActionOutcome, ActionResult


ACTION_DELTAS: dict[Action, Position] = {
    Action.UP: (0, -1),
    Action.DOWN: (0, 1),
    Action.LEFT: (-1, 0),
    Action.RIGHT: (1, 0),
    Action.WAIT: (0, 0),
}


def normalize_action(action: Action | str) -> Action:
    try:
        return action if isinstance(action, Action) else Action(str(action).lower())
    except ValueError as exc:
        raise ValueError(f"Unsupported action: {action!r}") from exc


def resolve_action(
    environment: Environment,
    agent_id: str,
    position: Position,
    action: Action | str,
) -> ActionResult:
    """Resolve one action against static terrain, without considering the peer."""
    normalized = normalize_action(action)
    dx, dy = ACTION_DELTAS[normalized]
    target = (position[0] + dx, position[1] + dy)

    if normalized is Action.WAIT:
        return ActionResult(
            agent_id, normalized, position, target, position, ActionOutcome.WAITED
        )

    if not environment.is_in_bounds(target):
        return ActionResult(
            agent_id, normalized, position, target, position,
            ActionOutcome.BLOCKED_BOUNDARY, "BLOCKED_BOUNDARY",
        )

    if not environment.is_traversable(target):
        return ActionResult(
            agent_id, normalized, position, target, position,
            ActionOutcome.BLOCKED_OBSTACLE, "BLOCKED_OBSTACLE",
        )

    return ActionResult(
        agent_id, normalized, position, target, target, ActionOutcome.MOVED
    )


def resolve_joint_actions(
    environment: Environment,
    position_a: Position,
    action_a: Action | str,
    position_b: Position,
    action_b: Action | str,
) -> tuple[ActionResult, ActionResult]:
    """Resolve both actions from the same pre-step snapshot.

    Both terrain checks happen before either agent's position is updated.
    Agents do not block one another. If both legally choose the same free
    target, both finish there and the simulator's rendezvous check succeeds.
    """
    result_a = resolve_action(environment, "A", position_a, action_a)
    result_b = resolve_action(environment, "B", position_b, action_b)
    return result_a, result_b
