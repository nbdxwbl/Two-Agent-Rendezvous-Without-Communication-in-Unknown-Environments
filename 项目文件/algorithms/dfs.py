"""Online left-/right-priority depth-first exploration on a partially known grid."""

from __future__ import annotations

from functools import lru_cache

from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState
from algorithms.base_algorithm import BaseAlgorithm
from algorithms.directional_search import (
    action_between,
    relative_action_order,
    sample_initial_heading,
    wall_contact_decision,
    ACTION_DELTAS,
)


@lru_cache(maxsize=8)
def _local_order(heading, handedness):
    # LocalObservation orders its cells as center, up, right, down, left.
    indices = {Action.UP: 1, Action.RIGHT: 2, Action.DOWN: 3, Action.LEFT: 4}
    return tuple((action, indices[action]) for action in relative_action_order(heading, handedness))


class DepthFirstExplorationPolicy(BaseAlgorithm):
    """Frontier-aware online DFS with an explicit parent stack.

    A left-handed instance uses Left > Forward > Right for new branches;
    a right-handed instance uses Right > Forward > Left. The back direction is checked last for an undiscovered branch. When
    no unvisited branch exists, DFS physically returns to its recorded parent.

    The local frontier is a known-FREE, not-yet-discovered neighbor. These
    cells are preferred over backtracking. The exact relative direction
    order is preserved; the backward direction is the final fourth candidate.
    """

    name = "dfs"
    VERSION = "1.1"

    def __init__(
        self,
        handedness: str = "left",
    ) -> None:
        if handedness not in {"left", "right"}:
            raise ValueError("handedness must be 'left' or 'right'")
        self.handedness = handedness
        self.reset()

    def reset(self, seed: int | None = None) -> None:
        self.initial_heading = sample_initial_heading(seed)
        self._heading = self.initial_heading
        self._stack: list[Position] = []
        # O(1) position -> stack-index lookup for backtrack reconciliation.
        # The list remains the canonical ordered DFS path; this index is kept
        # in sync by the helpers below.  Detect list replacement as a safety
        # net for existing tests/extensions that assign ``_stack`` directly.
        self._stack_index: dict[Position, int] = {}
        self._stack_index_source = self._stack
        self._parent: dict[Position, Position | None] = {}
        self._discovered: set[Position] = set()
        self._pending: tuple[Position, Position, str] | None = None
        self._pending_reconciled_step: int | None = None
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

    def _allow_initial_straight(
        self,
        observation: AgentObservation,
        current: Position,
        forward_target: Position,
    ) -> bool:
        """Hook for subclasses to veto the initial straight-ahead move.

        The default keeps the original DFS behavior exactly. Specialized
        policies can compare the information value of this move with other
        locally available exploration moves before committing DFS state.
        """
        return True

    def _allow_initial_alignment(
        self,
        observation: AgentObservation,
        current: Position,
        alignment_target: Position,
    ) -> bool:
        """Hook for subclasses to veto a wall-contact alignment move."""
        return True

    def _stop_initial_approach_at_explored(
        self,
        observation: AgentObservation,
        current: Position,
        forward_target: Position,
    ) -> bool:
        """Hook for policies that treat a previously explored cell as a limit.

        The default is deliberately false to preserve the behavior of the
        existing DFS, short_dfs, cut_dfs, and edge algorithms.
        """
        return False

    def _stop_initial_approach_at_wall(
        self,
        observation: AgentObservation,
        current: Position,
    ) -> bool:
        """Hook for policies that leave open-space cruising at any wall."""
        return False

    def _choose_frontier_candidate(
        self,
        observation: AgentObservation,
        current: Position,
        candidates: list[tuple[Action, Position]],
    ) -> tuple[Action, Position]:
        """Reapply the configured wall-side alignment at every new wall.

        ``_wall_contacted`` only controls the initial straight-ahead approach;
        it must not disable wall alignment for the rest of the exploration.
        Match Edge's local decision: whenever a front wall is detected, prefer
        its valid hand-alignment move if that move is an undiscovered candidate.
        If no such candidate is available, preserve the ordinary L-F-R-B /
        R-F-L-B candidate order.
        """
        _, alignment = wall_contact_decision(
            observation, self._heading, self.handedness
        )
        if alignment is not None:
            for candidate in candidates:
                if candidate[0] is alignment:
                    return candidate
        return candidates[0]

    def _ensure_stack_index(self) -> None:
        """Synchronize the auxiliary index if external code replaced the list."""
        if self._stack_index_source is not self._stack:
            self._stack_index = {position: index for index, position in enumerate(self._stack)}
            self._stack_index_source = self._stack

    def _set_stack(self, positions: list[Position]) -> None:
        """Replace the DFS path and rebuild its index (rare recovery/route event)."""
        self._stack = list(positions)
        self._stack_index = {position: index for index, position in enumerate(self._stack)}
        self._stack_index_source = self._stack

    def _append_stack(self, position: Position) -> None:
        self._ensure_stack_index()
        self._stack_index[position] = len(self._stack)
        self._stack.append(position)

    def _truncate_stack(self, last_index: int) -> None:
        """Keep stack[0:last_index+1], updating only the removed suffix."""
        self._ensure_stack_index()
        if last_index < 0:
            self._set_stack([])
            return
        if last_index >= len(self._stack) - 1:
            return
        for position in self._stack[last_index + 1:]:
            self._stack_index.pop(position, None)
        del self._stack[last_index + 1:]

    def _stack_position_index(self, position: Position) -> int | None:
        self._ensure_stack_index()
        return self._stack_index.get(position)

    def _initialize(self, start: Position) -> None:
        if not self._stack:
            self._set_stack([start])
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
                    # In the normal descend case origin is the stack top.  The
                    # index fallback preserves the defensive legacy behavior.
                    if not self._stack or self._stack[-1] != origin:
                        if self._stack_position_index(origin) is None:
                            self._set_stack([origin])
                    self._append_stack(target)
            elif kind == "backtrack":
                if len(self._stack) >= 2 and self._stack[-2] == current:
                    self._truncate_stack(len(self._stack) - 2)
                else:
                    index = self._stack_position_index(current)
                    if index is not None:
                        self._truncate_stack(index)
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
            self._set_stack([current])
            self._parent.setdefault(current, None)
            self._discovered.add(current)
            self._pending = None

    def select_action(self, observation: AgentObservation) -> Action:
        current = observation.position
        self._initialize(current)
        observation_step = getattr(observation, "step", None)
        if observation_step is not None and self._pending_reconciled_step == observation_step:
            # CutDFS reconciles before pruning; skip the duplicate inherited
            # reconciliation for this same observation only.
            self._pending_reconciled_step = None
        else:
            self._reconcile_pending(current)
            self._pending_reconciled_step = None

        # The overwhelmingly common case is already the stack top.  Check it
        # first so ordinary DFS decisions are O(1), not a full list scan.
        if not self._stack or self._stack[-1] != current:
            index = self._stack_position_index(current)
            if index is None:
                self._set_stack([current])
                self._parent.setdefault(current, None)
                self._discovered.add(current)
            else:
                self._truncate_stack(index)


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
            if not contacted and forward_state is CellState.FREE:
                if self._stop_initial_approach_at_wall(observation, current):
                    self._wall_contacted = True
                elif forward_target in self._approach_seen:
                    if self._stop_initial_approach_at_explored(
                        observation, current, forward_target
                    ):
                        self._wall_contacted = True
                elif (
                    forward_target not in self._discovered
                    and not observation.has_visited(forward_target)
                ):
                    if self._allow_initial_straight(
                        observation, current, forward_target
                    ):
                        self._discovered.add(forward_target)
                        self._parent[forward_target] = current
                        self._pending = (current, forward_target, "descend")
                        self._approach_seen.add(forward_target)
                        return self._heading
                else:
                    # A known loop/revisited cell prevents an endless straight run.
                    self._wall_contacted = True
            elif contacted:
                self._wall_contacted = True
                if alignment_action is not None:
                    adx, ady = ACTION_DELTAS[alignment_action]
                    alignment_target = (current[0] + adx, current[1] + ady)
                    if (
                        alignment_target not in self._discovered
                        and not observation.has_visited(alignment_target)
                        and self._allow_initial_alignment(
                            observation, current, alignment_target
                        )
                    ):
                        self._discovered.add(alignment_target)
                        self._parent[alignment_target] = current
                        self._pending = (current, alignment_target, "descend")
                        self._heading = alignment_action
                        return alignment_action

        selected = self._local_branch(observation, current)
        if selected is not None:
            action, target = selected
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

    def _local_branch(self, observation, current):
        if (getattr(observation, "_static_terrain", False)
                and type(self)._choose_frontier_candidate
                is DepthFirstExplorationPolicy._choose_frontier_candidate):
            # The static verification cross already contains the exact four
            # neighbour states and their coordinates, in sensor order.
            cells = observation.latest_observation.cells
            order = _local_order(self._heading, self.handedness)
            hand, forward, opposite, back = order
            if (cells[hand[1]].state is not CellState.OBSTACLE
                    and cells[forward[1]].state is CellState.OBSTACLE):
                order = (opposite, hand, forward, back)
            for action, index in order:
                cell = cells[index]
                if (cell.state is CellState.FREE and cell.position not in self._discovered
                        and not observation.has_visited(cell.position)):
                    return action, cell.position
            return None
        x, y = current
        candidates = []
        for action in relative_action_order(self._heading, self.handedness):
            dx, dy = ACTION_DELTAS[action]
            target = (x + dx, y + dy)
            if (target not in self._discovered
                    and observation.known_state(target) is CellState.FREE
                    and not observation.has_visited(target)):
                candidates.append((action, target))

        if candidates:
            return self._choose_frontier_candidate(observation, current, candidates)
        return None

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
    def __init__(self) -> None:
        super().__init__(handedness="left")


class RightPriorityDFS(DepthFirstExplorationPolicy):
    def __init__(self) -> None:
        super().__init__(handedness="right")
