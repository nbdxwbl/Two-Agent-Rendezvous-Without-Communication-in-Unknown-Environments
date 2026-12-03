"""Open-space and explored-area-boundary variant of Edge.

ExploreEdge is a separate policy derived from Edge. It preserves the
original Edge/CutDFS search stack, branch order, shortest-path backtracking,
pruning, evacuation, and final edge-perimeter navigation. It changes only local
exploration decisions:

1. In open space, continue the current heading while the forward cell is
   known FREE and is not part of the previously explored footprint. A known
   obstacle in the local 8-neighborhood delegates to the original Edge
   decision (including its initial approach/alignment); it does not force an
   early phase change. Map limits are ordinary walls.
2. When the forward direction meets previously explored space, follow the
   boundary of the accumulated explored map footprint. Boundary-following is
   active only while the agent is actually adjacent to that footprint on its
   configured hand side. Stale boundary-following state is cleared as soon as
   that hand-side contact is lost, allowing open-space straight motion to
   resume. The footprint is the set of cells known before the current local
   observation, not merely the ordered movement trajectory or physically
   visited cells.

There is deliberately no information-gain / newly-visible-cell ranking.
When neither rule applies, the original Edge/DFS handedness order decides.
"""
from __future__ import annotations

from algorithms.edge import Edge
from algorithms.directional_search import ACTION_DELTAS, turn_action
from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState


class ExploreEdge(Edge):
    """Edge with open-space continuation and explored-area boundary following."""

    name = "explore_edge"
    VERSION = "2.4"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._explored_boundary_following = False
        self._open_space_straight_moves = 0
        self._explored_boundary_moves = 0
        # Snapshot the known-map footprint at each previous decision. The
        # current five-cell observation is new information and must not by
        # itself make every adjacent cell look like an old explored boundary.
        self._previous_known_region: set[Position] = set()
        self._known_region_initialized = False
        # Decision-scoped lookup caches. The immutable observation is fixed
        # for one select_action call, so each local cell/wall predicate need
        # only be evaluated once even when several ExploreEdge rules overlap.
        # Hold the immutable observation itself, rather than only id(obs):
        # retaining the reference prevents Python from reusing an object id
        # while cached entries from the previous decision still exist.
        self._decision_cache_observation: AgentObservation | None = None
        self._decision_state_cache: dict[Position, CellState | None] = {}
        self._decision_explored_cache: dict[Position, bool] = {}
        self._decision_wall_cache: dict[Position, bool] = {}

    def _commit_previous_known_region(self, observation: AgentObservation) -> None:
        """Advance the previous-known FREE footprint in O(1) new observations.

        The map is static and knowledge is monotonic. After the first decision,
        every newly known cell must belong to the latest five-cell observation;
        all older FREE cells are already in _previous_known_region. This is
        exactly equivalent to rebuilding the full set from known_cells after
        every decision, without repeatedly sorting and scanning the full map.
        """
        if not self._known_region_initialized:
            # Preserve the public policy behavior even if an external caller's
            # first observation already contains more than the simulator's
            # usual step-zero five cells.
            self._previous_known_region.update(
                cell.position for cell in observation.known_cells
                if cell.state is CellState.FREE
            )
            self._known_region_initialized = True
            return

        latest = getattr(observation, "latest_observation", None)
        cells = getattr(latest, "cells", None)
        if cells is None:
            # Compatibility for lightweight observation doubles.
            cells = observation.known_cells
        self._previous_known_region.update(
            cell.position for cell in cells if cell.state is CellState.FREE
        )

    def select_action(self, observation: AgentObservation) -> Action:
        """Use one memoization epoch per immutable observation decision."""
        try:
            return super().select_action(observation)
        finally:
            self._commit_previous_known_region(observation)

    def _ensure_decision_cache(self, observation: AgentObservation) -> None:
        raw = self._raw_observation(observation)
        if raw is not self._decision_cache_observation:
            self._decision_cache_observation = raw
            self._decision_state_cache.clear()
            self._decision_explored_cache.clear()
            self._decision_wall_cache.clear()

    def _known_state_cached(
        self, observation: AgentObservation, position: Position
    ) -> CellState | None:
        self._ensure_decision_cache(observation)
        if position in self._decision_state_cache:
            return self._decision_state_cache[position]
        state = self._raw_observation(observation).known_state(position)
        self._decision_state_cache[position] = state
        return state

    def _raw_observation(self, observation: AgentObservation) -> AgentObservation:
        return self._physical_observation or observation

    def _explored_region(self, observation: AgentObservation) -> set[Position]:
        """Previously observed spatial footprint, not just visited route cells.

        The current observation is intentionally excluded: its cells have
        only just become visible at this decision. The previous known-map
        snapshot captures the already explored area, including the cross-shaped
        visibility footprint accumulated along the route.
        """
        region = set(self._previous_known_region)
        raw = self._raw_observation(observation)
        # The explored area is traversable/known-FREE space. Known obstacles
        # are handled by the wall rule, not treated as an explored region.
        # Unknown cells marked PRUNED are not observations and must not create
        # artificial explored boundaries.
        region.update(
            position for position in self._pruned_cells
            if raw.known_state(position) is CellState.FREE
        )
        return region

    def _is_explored_cell(self, observation: AgentObservation, position: Position) -> bool:
        """Equivalent to membership in _explored_region, without a set copy."""
        self._ensure_decision_cache(observation)
        cached = self._decision_explored_cache.get(position)
        if cached is not None:
            return cached
        explored = position in self._previous_known_region or (
            position in self._pruned_cells
            and self._known_state_cached(observation, position) is CellState.FREE
        )
        self._decision_explored_cache[position] = explored
        return explored

    @staticmethod
    def _surrounding_positions(current: Position) -> tuple[Position, ...]:
        """The eight neighboring cells around the current position."""
        x, y = current
        return tuple(
            (x + dx, y + dy)
            for dy in (-1, 0, 1)
            for dx in (-1, 0, 1)
            if (dx, dy) != (0, 0)
        )

    def _known_wall_in_surroundings(
        self, observation: AgentObservation, current: Position
    ) -> bool:
        """All observed walls, including map limits, have the same semantics."""
        self._ensure_decision_cache(observation)
        cached = self._decision_wall_cache.get(current)
        if cached is not None:
            return cached
        has_wall = any(
            self._known_state_cached(observation, position) is CellState.OBSTACLE
            for position in self._surrounding_positions(current)
        )
        self._decision_wall_cache[current] = has_wall
        return has_wall

    def _is_open_straight_approach(
        self, observation: AgentObservation, current: Position
    ) -> bool:
        """True when the forward cell is known FREE and outside the old area."""
        if self._known_wall_in_surroundings(observation, current):
            return False

        # Side contact with the old explored area does not end open-space
        # cruising. The agent keeps its heading until the *forward cell*
        # itself belongs to the previously explored footprint. This avoids
        # turning merely because an old route or its visibility halo is beside
        # the current position (the reported A steps 20/22/29 regression).
        x, y = current
        fdx, fdy = ACTION_DELTAS[self._heading]
        forward = (x + fdx, y + fdy)
        if self._is_explored_cell(observation, forward):
            return False

        # Straight cruising also requires a known-FREE forward target.
        return self._known_state_cached(observation, forward) is CellState.FREE

    def _forward_meets_explored_region(
        self, observation: AgentObservation, current: Position
    ) -> bool:
        dx, dy = ACTION_DELTAS[self._heading]
        forward = (current[0] + dx, current[1] + dy)
        return self._is_explored_cell(observation, forward)

    def _hand_side_touches_explored_region(
        self,
        observation: AgentObservation,
        action: Action,
        target: Position,
    ) -> bool:
        hand_action = turn_action(action, self.handedness)
        dx, dy = ACTION_DELTAS[hand_action]
        side_cell = (target[0] + dx, target[1] + dy)
        return self._is_explored_cell(observation, side_cell)

    def _current_hand_side_touches_explored_region(
        self, observation: AgentObservation, current: Position
    ) -> bool:
        """Whether the current cell is still alongside the explored footprint.

        This prevents a latched boundary-following flag from forcing a turn
        after the agent has already moved away from the explored-area edge.
        """
        return self._hand_side_touches_explored_region(
            observation, self._heading, current
        )

    def _allow_initial_straight(
        self,
        observation: AgentObservation,
        current: Position,
        forward_target: Position,
    ) -> bool:
        """Apply only the two requested rules; no information-gain score."""
        # A nearby physical wall belongs to Edge's original approach/contact
        # logic. Do not veto its straight move merely because a wall is behind
        # or diagonal: Edge itself decides whether alignment is necessary.
        if self._known_wall_in_surroundings(observation, current):
            return super()._allow_initial_straight(
                observation, current, forward_target
            )
        allowed = self._is_open_straight_approach(observation, current)
        if allowed:
            self._open_space_straight_moves += 1
        return allowed

    def _stop_initial_approach_at_explored(
        self,
        observation: AgentObservation,
        current: Position,
        forward_target: Position,
    ) -> bool:
        if self._known_wall_in_surroundings(observation, current):
            return super()._stop_initial_approach_at_explored(
                observation, current, forward_target
            )
        if self._is_explored_cell(observation, forward_target):
            self._explored_boundary_following = True
            return True
        return False

    def _stop_initial_approach_at_wall(
        self,
        observation: AgentObservation,
        current: Position,
    ) -> bool:
        # Edge's wall_contact_decision owns initial alignment. The former
        # eight-neighbor veto incorrectly changed a rear wall into contact.
        return super()._stop_initial_approach_at_wall(observation, current)

    def _choose_frontier_candidate(
        self,
        observation: AgentObservation,
        current: Position,
        candidates: list[tuple[Action, Position]],
    ) -> tuple[Action, Position]:
        if not candidates:
            raise ValueError("ExploreEdge requires at least one local candidate")

        # Physical-wall decisions take precedence over both extensions.
        # Use the parent's exact choice, with its existing candidate order.
        if self._known_wall_in_surroundings(observation, current):
            self._explored_boundary_following = False
            return super()._choose_frontier_candidate(observation, current, candidates)

        forward_meets_area = self._forward_meets_explored_region(
            observation, current
        )
        current_hand_side_contact = self._current_hand_side_touches_explored_region(
            observation, current
        )

        # Start boundary following only when straight ahead meets the old
        # explored footprint. Once started, keep it active while the configured
        # hand side remains in contact. If both the forward trigger and current
        # hand-side contact are absent, clear the stale latch; it must not force
        # a turn after the agent has already left the explored-area boundary.
        if forward_meets_area:
            self._explored_boundary_following = True
        elif self._explored_boundary_following and not current_hand_side_contact:
            self._explored_boundary_following = False

        if self._explored_boundary_following and (
            forward_meets_area or current_hand_side_contact
        ):
            boundary_candidates = [
                item for item in candidates
                if not self._is_explored_cell(observation, item[1])
                and self._hand_side_touches_explored_region(
                    observation, item[0], item[1]
                )
            ]
            if boundary_candidates:
                self._explored_boundary_moves += 1
                return boundary_candidates[0]

            # No legal hand-side continuation: release the latch. Do not
            # invent an additional outside-area ranking or straight override.
            self._explored_boundary_following = False

        # Rule 1: if there is no known wall nearby and the forward cell has not
        # belonged to the previously explored area, continue in the current
        # heading. Side/diagonal proximity to old route cells does not force a
        # turn; this is the critical correction for the reported steps.
        if self._is_open_straight_approach(observation, current):
            straight = next(
                (item for item in candidates if item[0] is self._heading), None
            )
            if straight is not None:
                self._open_space_straight_moves += 1
                self._explored_boundary_following = False
                return straight

        # Neither special rule applies: preserve the original Edge order.
        return super()._choose_frontier_candidate(observation, current, candidates)

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update(
            algorithm=self.name,
            version=self.VERSION,
            open_space_rule=(
                "continue_heading_when_forward_cell_is_known_free_and_not_previously_explored;"
                "known_walls_delegate_to_original_edge_including_initial_approach;"
                "map_limits_indistinguishable_from_obstacles"
            ),
            explored_region_rule=(
                "follow_boundary_of_previous_known_map_footprint_not_visited_trajectory;"
                "start_when_forward_meets_old_region;"
                "continue_while_forward_or_hand_side_contact_is_present"
            ),
            explored_region_membership="previous_decision_known_free_cells_plus_known_free_pruned_cells",
            local_tie_break_order=(
                "original_edge_physical_wall_decision;"
                "otherwise_active_hand_side_explored_boundary_when_in_contact;"
                "otherwise_open_space_straight_until_forward_old_area_or_forward_wall;"
                "otherwise_original_edge_handedness"
            ),
            local_exploration_policy=(
                "original_edge_at_physical_walls_else_explored_area_contact_else_straight_else_original_edge"
            ),
            decision_cache_policy=(
                "one_cache_epoch_per_immutable_observation_reference;"
                "state_explored_and_wall_queries_are_memoized_only_within_that_decision"
            ),
            open_space_straight_moves=self._open_space_straight_moves,
            explored_boundary_moves=self._explored_boundary_moves,
            reserved_navigation_priority=(
                "do_not_interrupt_active_bfs_backtrack_pruning_evacuation_or_final_edge_route"
            ),
        )
        return config
