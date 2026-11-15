"""ExploreEdge variant that compares explored half-planes only at front walls."""
from __future__ import annotations

from algorithms.explore_edge import ExploreEdge
from algorithms.directional_search import ACTION_DELTAS, turn_action
from simulation.records import Action, AgentObservation, CellState
from maps.base_map import Position


class Away(ExploreEdge):
    """Continue straight unless a front wall requires a turn.

    At a front-wall encounter, compare the number of privately known FREE
    cells on either side of the line through the agent parallel to the wall
    normal. Prefer the legal tangent leading into the less explored half-plane;
    ties use the configured left/right priority.

    Unlike the previous implementation, Away does not latch a local wall hand
    or follow a physical wall after turning. ExploreEdge's explored-footprint
    boundary rule, DFS/CutDFS navigation and the inherited final Edge cruise
    remain intact.
    """

    name = "away"
    VERSION = "1.2"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._away_checks = 0
        self._away_ties = 0
        self._away_forced_turns = 0
        self._away_blocked_preference_fallbacks = 0
        self._away_no_tangent_fallbacks = 0
        self._away_last_counts: tuple[int, int] | None = None

    def _allow_initial_alignment(
        self, observation, current, alignment_target
    ) -> bool:
        # Let the Away frontier hook make the same front-wall decision as it
        # does later in exploration. The inherited edge phase is untouched.
        if not self._edge_active:
            return False
        return super()._allow_initial_alignment(
            observation, current, alignment_target
        )

    def _front_wall_normal(
        self, observation: AgentObservation, current: Position
    ) -> Action | None:
        """Return the forward wall normal; side/rear/diagonal walls do not count."""
        raw = self._raw_observation(observation)
        dx, dy = ACTION_DELTAS[self._heading]
        forward = (current[0] + dx, current[1] + dy)
        if raw.known_state(forward) is CellState.OBSTACLE:
            return self._heading
        return None

    def _half_plane_counts(
        self,
        observation: AgentObservation,
        current: Position,
        normal: Action,
    ) -> tuple[int, int]:
        """Count unique known-FREE cells on either side of the normal line.

        Cells on the dividing line are excluded. Only the agent's private,
        currently observed FREE map is consulted; UNKNOWN and obstacle cells
        never contribute.
        """
        tangent = turn_action(normal, "left")
        tx, ty = ACTION_DELTAS[tangent]
        left = right = 0
        free = {
            cell.position
            for cell in observation.known_cells
            if cell.state is CellState.FREE
        }
        for x, y in free:
            side = (x - current[0]) * tx + (y - current[1]) * ty
            if side > 0:
                left += 1
            elif side < 0:
                right += 1
        return left, right

    def _choose_at_front_wall(
        self,
        observation: AgentObservation,
        current: Position,
        candidates: list[tuple[Action, Position]],
        normal: Action,
    ) -> tuple[Action, Position]:
        """Choose a legal tangent, falling back to the other side if blocked."""
        left_action = turn_action(normal, "left")
        right_action = turn_action(normal, "right")
        tangents = {
            action: (action, position)
            for action, position in candidates
            if action in (left_action, right_action)
        }

        if not tangents:
            # No legal side turn. Preserve the parent's candidate/backtrack
            # behavior (e.g. an available backward branch or CutDFS BFS route).
            self._away_no_tangent_fallbacks += 1
            return candidates[0]

        if len(tangents) == 1:
            # The preferred route is blocked/unavailable: take the only legal
            # side instead of trying to enter an ineligible cell.
            self._away_forced_turns += 1
            return next(iter(tangents.values()))

        raw = self._raw_observation(observation)
        left_count, right_count = self._half_plane_counts(raw, current, normal)
        self._away_checks += 1
        self._away_last_counts = (left_count, right_count)

        if left_count < right_count:
            preferred = left_action
        elif right_count < left_count:
            preferred = right_action
        else:
            self._away_ties += 1
            # Preserve ExploreEdge/Edge's exact configured default turn
            # semantics on ties (including its front-wall hand alignment).
            return super()._choose_frontier_candidate(
                observation, current, candidates
            )

        if preferred in tangents:
            return tangents[preferred]

        # Defensive fallback: the less-explored/default side is not a legal
        # frontier candidate, so use the other legal tangent.
        alternate = right_action if preferred is left_action else left_action
        self._away_blocked_preference_fallbacks += 1
        if alternate in tangents:
            return tangents[alternate]
        return candidates[0]

    def _choose_nonwall_candidate(
        self,
        observation: AgentObservation,
        current: Position,
        candidates: list[tuple[Action, Position]],
    ) -> tuple[Action, Position]:
        """Keep ExploreEdge's explored-footprint rule without physical-wall latching.

        Physical side walls do not suppress straight travel. The inherited
        explored-area boundary behavior remains a separate ExploreEdge rule.
        """
        raw = self._raw_observation(observation)
        explored = self._explored_region(observation)
        forward_meets_area = self._forward_meets_explored_region(
            observation, current
        )
        current_hand_side_contact = self._current_hand_side_touches_explored_region(
            observation, current
        )

        if forward_meets_area:
            self._explored_boundary_following = True
        elif self._explored_boundary_following and not current_hand_side_contact:
            self._explored_boundary_following = False

        if self._explored_boundary_following and (
            forward_meets_area or current_hand_side_contact
        ):
            boundary_candidates = [
                item
                for item in candidates
                if item[1] not in explored
                and self._hand_side_touches_explored_region(
                    observation, item[0], item[1]
                )
            ]
            if boundary_candidates:
                self._explored_boundary_moves += 1
                return boundary_candidates[0]
            self._explored_boundary_following = False

        dx, dy = ACTION_DELTAS[self._heading]
        forward = (current[0] + dx, current[1] + dy)
        if (
            raw.known_state(forward) is CellState.FREE
            and not self._is_explored_cell(observation, forward)
        ):
            straight = next(
                (item for item in candidates if item[0] is self._heading), None
            )
            if straight is not None:
                self._open_space_straight_moves += 1
                self._explored_boundary_following = False
                return straight

        # Candidates are already ordered L-F-R-B / R-F-L-B by the inherited
        # DFS machinery. This fallback also preserves dead-end/BFS backtracking.
        return candidates[0]

    def _choose_frontier_candidate(
        self,
        observation: AgentObservation,
        current: Position,
        candidates: list[tuple[Action, Position]],
    ) -> tuple[Action, Position]:
        if not candidates:
            raise ValueError("Away requires at least one local candidate")

        if self._edge_active:
            return super()._choose_frontier_candidate(
                observation, current, candidates
            )

        normal = self._front_wall_normal(observation, current)
        if normal is not None:
            # A physical front wall supersedes explored-footprint following.
            self._explored_boundary_following = False
            return self._choose_at_front_wall(
                observation, current, candidates, normal
            )

        # No forward obstacle: do not react to side/rear/diagonal walls.
        # Continue straight whenever that is a legal new frontier; otherwise
        # retain ExploreEdge's explored-area boundary and inherited fallback.
        return self._choose_nonwall_candidate(
            observation, current, candidates
        )

    def _select_backtrack_action(self, observation, current):
        # A dead end releases any explored-footprint boundary latch and uses
        # the original CutDFS shortest known-FREE return route. It may transit
        # through visited/pruned FREE cells without treating them as branches.
        self._explored_boundary_following = False
        return super()._select_backtrack_action(observation, current)

    def get_config(self):
        config = super().get_config()
        config.update(
            algorithm=self.name,
            version=self.VERSION,
            away_rule=(
                "compare_known_free_half_planes_only_when_forward_cell_is_obstacle;"
                "otherwise_continue_straight_when_forward_frontier_is_legal"
            ),
            open_space_rule=(
                "continue_heading_when_forward_frontier_is_known_free_even_if_side_walls_exist;"
                "front_obstacle_uses_away_half_plane_choice;"
                "side_rear_and_diagonal_walls_do_not_trigger_away_judgment"
            ),
            local_tie_break_order=(
                "front_physical_wall_away_half_plane_choice;"
                "otherwise_explored_area_boundary_when_active;"
                "otherwise_straight_when_forward_frontier_is_legal;"
                "otherwise_inherited_candidate_order_and_cut_dfs_backtracking"
            ),
            local_exploration_policy=(
                "front_wall_half_plane_choice_else_explore_edge_area_boundary_else_straight_else_inherited_dfs"
            ),
            away_count_scope="all_private_observed_free_cells_exclude_dividing_line",
            away_tie_rule="configured_default_handedness",
            away_blocked_turn_rule=(
                "use_the_only_legal_tangent_when_preferred_tangent_is_unavailable;"
                "if_no_legal_tangent_keep_parent_candidate_or_backtracking_behavior"
            ),
            wall_following="disabled_physical_wall_following",
            away_wall_following="disabled_no_local_wall_hand_latch",
            away_navigation="inherited_cut_dfs_bfs_backtracking_and_evacuation",
            away_fallback="inherited_edge_perimeter_cruise_without_half_plane_checks",
            away_checks=self._away_checks,
            away_ties=self._away_ties,
            away_last_counts=self._away_last_counts,
            away_forced_turns=self._away_forced_turns,
            away_blocked_preference_fallbacks=self._away_blocked_preference_fallbacks,
            away_no_tangent_fallbacks=self._away_no_tangent_fallbacks,
        )
        return config
