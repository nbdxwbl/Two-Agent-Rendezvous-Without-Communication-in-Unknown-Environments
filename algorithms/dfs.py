"""Online left-/right-priority depth-first exploration on a partially known grid."""

from __future__ import annotations

from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState
from algorithms.base_algorithm import BaseAlgorithm
from algorithms.directional_search import (
    action_between,
    known_free_neighbors,
    normalize_heading,
    local_frontier_candidates,
    wall_contact_decision,
    ACTION_DELTAS,
)


class DepthFirstExplorationPolicy(BaseAlgorithm):
    """Frontier-aware online DFS with an explicit parent stack.

    A left-handed instance uses Left > Forward > Right for new branches;
    a right-handed instance uses Right > Forward > Left. The back direction
    is not considered a new branch: when no unvisited branch exists, DFS
    physically returns to the parent recorded in its stack.

    The local frontier is a known-FREE, not-yet-discovered neighbor. These
    cells are preferred over backtracking. The exact relative direction
    order is preserved; at the root, where no parent exists, the backward
    direction is the final fourth candidate.
    """

    name = "dfs"
    VERSION = "1.0"

    def __init__(
        self,
        handedness: str = "left",
        initial_heading: Action | str = Action.UP,
    ) -> None:
        if handedness not in {"left", "right"}:
            raise ValueError("handedness must be 'left' or 'right'")
        self.handedness = handedness
        self.initial_heading = normalize_heading(initial_heading)
        self.reset()

    def reset(self, seed: int | None = None) -> None:
        self._heading = self.initial_heading
        self._stack: list[Position] = []
        self._parent: dict[Position, Position | None] = {}
        self._discovered: set[Position] = set()
        self._pending: tuple[Position, Position, str] | None = None
        self._complete = False
        self._wall_contacted = False
        self._approach_seen: set[Position] = set()

    @property
    def wall_contacted(self) -> bool:
        return self._wall_contacted

    @property
    def is_complete(self) -> bool:
        return self._complete

    @property
    def search_stack(self) -> tuple[Position, ...]:
        return tuple(self._stack)

    @property
    def parent_map(self) -> dict[Position, Position | None]:
        return dict(self._parent)

    def get_config(self) -> dict[str, object]:
        return {
            "version": self.VERSION,
            "handedness": self.handedness,
            "initial_heading": self.initial_heading.value,
            "search_structure": "dfs_stack",
            "branch_order": (
                "left_forward_right" if self.handedness == "left"
                else "right_forward_left"
            ),
            "backtracking": "recorded_parent_edge",
            "frontier_rule": "known_free_undiscovered_neighbors_before_parent_backtrack",
            "initial_motion": "straight_until_front_wall_or_known_loop",
            "wall_following": "left_hand" if self.handedness == "left" else "right_hand",
            "wall_contacted": self._wall_contacted,
            "information_scope": "private_known_map_only",
        }

    def _initialize(self, start: Position) -> None:
        if not self._stack:
            self._stack = [start]
            self._parent[start] = None
            self._discovered.add(start)
            self._approach_seen.add(start)

    def _reconcile_pending(self, current: Position) -> None:
        if self._pending is None:
            return
        origin, target, kind = self._pending
        if current == target:
            if kind == "descend":
                if not self._stack or self._stack[-1] != target:
                    if origin not in self._stack:
                        self._stack = [origin]
                    self._stack.append(target)
            elif kind == "backtrack":
                if current in self._stack:
                    self._stack = self._stack[: self._stack.index(current) + 1]
            self._pending = None
        elif current == origin:
            # A selected known-free move should normally succeed. If the
            # environment reports otherwise, allow the target to be retried.
            if kind == "descend":
                self._discovered.discard(target)
                self._parent.pop(target, None)
            self._pending = None
        else:
            # Defensive recovery if an external test harness relocates agent.
            self._stack = [current]
            self._parent.setdefault(current, None)
            self._discovered.add(current)
            self._pending = None

    def select_action(self, observation: AgentObservation) -> Action:
        current = observation.position
        self._initialize(current)
        self._reconcile_pending(current)

        if current not in self._stack:
            self._stack = [current]
            self._parent.setdefault(current, None)
            self._discovered.add(current)
        elif self._stack[-1] != current:
            self._stack = self._stack[: self._stack.index(current) + 1]


        # Phase 1: preserve the initial heading until the preferred hand-side
        # wall is observed or the forward cell is a known wall/boundary.
        # This deliberately overrides the handed branch order during approach.
        if not self._wall_contacted:
            dx, dy = ACTION_DELTAS[self._heading]
            forward_target = (current[0] + dx, current[1] + dy)
            forward_state = observation.known_state(forward_target)
            contacted, alignment_action = wall_contact_decision(
                observation, self._heading, self.handedness
            )
            if not contacted and forward_state is CellState.FREE and forward_target not in self._approach_seen:
                if forward_target not in self._discovered and not observation.has_visited(forward_target):
                    self._discovered.add(forward_target)
                    self._parent[forward_target] = current
                    self._pending = (current, forward_target, "descend")
                    self._approach_seen.add(forward_target)
                    return self._heading
                # A known loop/revisited cell prevents an endless straight run.
                self._wall_contacted = True
            elif contacted:
                self._wall_contacted = True
                if alignment_action is not None:
                    adx, ady = ACTION_DELTAS[alignment_action]
                    alignment_target = (current[0] + adx, current[1] + ady)
                    if alignment_target not in self._discovered and not observation.has_visited(alignment_target):
                        self._discovered.add(alignment_target)
                        self._parent[alignment_target] = current
                        self._pending = (current, alignment_target, "descend")
                        self._heading = alignment_action
                        return alignment_action

        candidates = [
            item for item in known_free_neighbors(
                observation, current, self._heading, self.handedness,
                include_back=True,
            )
            if item[1] not in self._discovered and not observation.has_visited(item[1])
        ]
        candidates = local_frontier_candidates(candidates)

        if candidates:
            action, target = candidates[0]
            self._discovered.add(target)
            self._parent[target] = current
            self._pending = (current, target, "descend")
            self._heading = action
            return action

        action = self._select_backtrack_action(observation, current)
        if action is not None:
            return action

        self._complete = True
        return Action.WAIT

    def _select_backtrack_action(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        """Select the next physical backtracking action.

        Subclasses may replace parent-edge backtracking while retaining the
        original DFS branch selection and stack management.
        """
        if len(self._stack) <= 1:
            return None
        parent = self._stack[-2]
        action = action_between(current, parent)
        self._pending = (current, parent, "backtrack")
        self._heading = action
        return action


# Explicit names are convenient for configuration files and experiment tables.
class LeftPriorityDFS(DepthFirstExplorationPolicy):
    def __init__(self, initial_heading: Action | str = Action.UP) -> None:
        super().__init__(handedness="left", initial_heading=initial_heading)


class RightPriorityDFS(DepthFirstExplorationPolicy):
    def __init__(self, initial_heading: Action | str = Action.UP) -> None:
        super().__init__(handedness="right", initial_heading=initial_heading)
