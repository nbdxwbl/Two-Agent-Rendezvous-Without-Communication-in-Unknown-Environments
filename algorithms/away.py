"""ExploreEdge with lazy, count-based three-lane explored-area prioritization."""
from __future__ import annotations

from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.directional_search import ACTION_DELTAS, turn_action
from maps.base_map import Position
from simulation.records import Action, AgentObservation, CellState


class Away(ExploreEdge):
    """ExploreEdge with three-row priority on local exploration decisions.

    Relative to the current heading, Away inspects three forward lanes in the
    agent's private, previously explored FREE footprint:

    * front: the lane directly ahead;
    * left: the parallel lane one cell to the left;
    * right: the parallel lane one cell to the right.

    Candidate lanes are ranked by the number of previously explored FREE cells:
    fewer explored cells means higher priority. If the best candidate rows have
    the same count, ExploreEdge keeps its original open-space, explored-boundary,
    wall-contact, and handedness decisions.

    Reserved BFS backtracking/evacuation routes and the Edge perimeter fallback
    bypass Away detection. Detection is lazy: it runs only if the inherited
    decision reaches a local exploration hook. When a BFS route reaches its
    target branch point, local exploration resumes in that same decision and
    Away detection is therefore re-enabled immediately.
    """

    name = "away"
    VERSION = "3.3"

    def reset(self, seed: int | None = None) -> None:
        super().reset(seed=seed)
        self._away_detection_enabled = True
        self._away_scan_active = False
        self._away_row_states: dict[str, int] | None = None
        self._away_scan_position: Position | None = None
        self._away_scan_heading: Action | None = None
        self._away_scan_step: int | None = None
        self._away_detection_steps = 0
        self._away_priority_overrides = 0
        self._away_initial_straight_overrides = 0
        self._away_initial_alignment_overrides = 0
        self._away_last_row_states: dict[str, int] | None = None
        self._explored_by_x: dict[int, set[int]] = {}
        self._explored_by_y: dict[int, set[int]] = {}
        self._explored_index_source_id = id(self._previous_known_region)
        self._explored_index_size = 0

    def _ensure_explored_line_index(self) -> None:
        """Rebuild the line index only if callers replaced the backing set."""
        if (
            self._explored_index_source_id == id(self._previous_known_region)
            and self._explored_index_size == len(self._previous_known_region)
        ):
            return
        by_x: dict[int, set[int]] = {}
        by_y: dict[int, set[int]] = {}
        for x, y in self._previous_known_region:
            by_x.setdefault(x, set()).add(y)
            by_y.setdefault(y, set()).add(x)
        self._explored_by_x = by_x
        self._explored_by_y = by_y
        self._explored_index_source_id = id(self._previous_known_region)
        self._explored_index_size = len(self._previous_known_region)

    def _index_new_previous_known_cells(self, cells) -> None:
        """Insert newly committed FREE cells into the row/column index."""
        self._ensure_explored_line_index()
        for cell in cells:
            if cell.state is not CellState.FREE:
                continue
            position = cell.position
            if position in self._previous_known_region:
                continue
            self._previous_known_region.add(position)
            x, y = position
            self._explored_by_x.setdefault(x, set()).add(y)
            self._explored_by_y.setdefault(y, set()).add(x)
            self._explored_index_size += 1

    def _detect_rows(
        self, observation: AgentObservation, current: Position
    ) -> dict[str, int]:
        """Count explored FREE cells in the forward ray and side parallel rows.

        The front lane starts one cell ahead of the agent and extends forward.
        The left and right lanes are the complete parallel grid lines one cell
        to either side of the agent; they include cells both ahead of and behind
        the current position. This is important when an agent has already
        explored a side row and then moves past those cells.

        Only cells in ExploreEdge's previous known-FREE footprint count; walls,
        UNKNOWN cells, and the current cell do not count as explored cells.
        """
        # Index the accumulated FREE footprint by rows and columns. The three
        # lane counts are line/ray queries, so scanning every previously known
        # cell at every decision is unnecessary.
        self._ensure_explored_line_index()
        fx, fy = ACTION_DELTAS[self._heading]
        left_action = turn_action(self._heading, "left")
        right_action = turn_action(self._heading, "right")
        lx, ly = ACTION_DELTAS[left_action]
        rx, ry = ACTION_DELTAS[right_action]
        cx, cy = current

        if fx:
            front_line = self._explored_by_y.get(cy, ())
            front_count = sum(value < cx for value in front_line) if fx < 0 else sum(
                value > cx for value in front_line
            )
            left_count = len(self._explored_by_y.get(cy + ly, ()))
            right_count = len(self._explored_by_y.get(cy + ry, ()))
        else:
            front_line = self._explored_by_x.get(cx, ())
            front_count = sum(value < cy for value in front_line) if fy < 0 else sum(
                value > cy for value in front_line
            )
            left_count = len(self._explored_by_x.get(cx + lx, ()))
            right_count = len(self._explored_by_x.get(cx + rx, ()))

        # A FREE cell can be newly PRUNED during the current decision, before
        # ExploreEdge commits the current five-cell observation into its
        # previous-footprint set. Include only those at-most-five new cells.
        raw = self._raw_observation(observation)
        latest = getattr(raw, "latest_observation", None)
        latest_cells = getattr(latest, "cells", None)
        if latest_cells is None:
            # Preserve compatibility for test/external observations without a
            # LocalObservation payload; this path is not used by Simulator.
            extras = (
                position for position in self._pruned_cells
                if position not in self._previous_known_region
                and raw.known_state(position) is CellState.FREE
            )
        else:
            extras = (
                cell.position for cell in latest_cells
                if cell.state is CellState.FREE
                and cell.position in self._pruned_cells
                and cell.position not in self._previous_known_region
            )
        for px, py in extras:
            dx, dy = px - cx, py - cy
            forward_distance = dx * fx + dy * fy
            lateral_distance = dx * lx + dy * ly
            if lateral_distance == 0 and forward_distance >= 1:
                front_count += 1
            elif lateral_distance == 1:
                left_count += 1
            elif lateral_distance == -1:
                right_count += 1

        return {"front": front_count, "left": left_count, "right": right_count}

    def _current_row_states(
        self, observation: AgentObservation, current: Position
    ) -> dict[str, int] | None:
        """Lazily scan once when a local exploration decision needs priorities.

        Shortest-path backtracking and evacuation return before any of the
        local exploration hooks call this method. Consequently Away performs
        no row detection while traversing a reserved BFS route. If the current
        position is the route target, the parent finishes the route and then
        reaches a local hook in the same decision, so the scan happens there.
        """
        if not self._away_detection_enabled or self._edge_active:
            return None
        if (
            self._away_scan_active
            and self._away_scan_position == current
            and self._away_scan_heading is self._heading
            and self._away_scan_step == observation.step
        ):
            return self._away_row_states

        self._away_row_states = self._detect_rows(observation, current)
        self._away_last_row_states = dict(self._away_row_states)
        self._away_scan_position = current
        self._away_scan_heading = self._heading
        self._away_scan_step = observation.step
        self._away_scan_active = True
        self._away_detection_steps += 1
        return self._away_row_states

    def select_action(self, observation: AgentObservation) -> Action:
        """Scan once per exploration decision, then run ExploreEdge unchanged."""
        # Keep ExploreEdge's decision-to-decision snapshot semantics. The
        # current observation is stored only after the action has been chosen,
        # so newly visible cells do not immediately count as old explored area.
        self._physical_observation = observation

        if self._edge_active:
            self._away_detection_enabled = False
            self._away_scan_active = False
            self._away_row_states = None
            self._away_last_row_states = None
        else:
            self._away_detection_enabled = True
            # Do not scan here. The inherited policy may choose a reserved BFS
            # backtrack/evacuation action before it reaches local exploration.
            # _current_row_states performs the scan lazily only when needed.
            self._away_scan_active = False
            self._away_row_states = None
            self._away_scan_position = None
            self._away_scan_heading = None
            self._away_scan_step = observation.step

        try:
            # Call Edge directly because its select_action is the next method
            # after ExploreEdge's snapshot wrapper in the MRO. The snapshot
            # wrapper above is reproduced here so detection runs before the
            # inherited decision without changing any parent algorithm code.
            return Edge.select_action(self, observation)
        finally:
            if not self._known_region_initialized:
                self._commit_previous_known_region(observation)
                # The first snapshot may contain arbitrary historical cells;
                # build the index once after preserving the old semantics.
                self._explored_index_source_id = -1
                self._ensure_explored_line_index()
            else:
                latest = getattr(observation, "latest_observation", None)
                cells = getattr(latest, "cells", None)
                if cells is None:
                    self._commit_previous_known_region(observation)
                    self._explored_index_source_id = -1
                    self._ensure_explored_line_index()
                else:
                    self._index_new_previous_known_cells(cells)
                    self._known_region_initialized = True
            self._away_scan_active = False
            if self._edge_active:
                # The action above may have activated the fallback. All later
                # perimeter-cruise decisions bypass Away detection entirely.
                self._away_detection_enabled = False
                self._away_row_states = None
                self._away_last_row_states = None

    def _has_legal_lower_count_side_candidate(
        self,
        observation: AgentObservation,
        current: Position,
        side: str,
        row_states: dict[str, int],
        reference_count: int,
    ) -> bool:
        """Whether a legal side candidate has fewer explored cells than reference."""
        if row_states[side] >= reference_count:
            return False
        action = turn_action(self._heading, side)
        dx, dy = ACTION_DELTAS[action]
        target = (current[0] + dx, current[1] + dy)
        return (
            observation.known_state(target) is CellState.FREE
            and target not in self._discovered
            and not observation.has_visited(target)
        )

    def _allow_initial_straight(
        self,
        observation: AgentObservation,
        current: Position,
        forward_target: Position,
    ) -> bool:
        """Yield initial straight approach to a legal side lane with fewer old cells."""
        rows = self._current_row_states(observation, current)
        if rows is not None:
            for side in ("left", "right"):
                if self._has_legal_lower_count_side_candidate(
                    observation, current, side, rows, rows["front"]
                ):
                    self._away_initial_straight_overrides += 1
                    return False
        return super()._allow_initial_straight(
            observation, current, forward_target
        )

    def _allow_initial_alignment(
        self,
        observation: AgentObservation,
        current: Position,
        alignment_target: Position,
    ) -> bool:
        """Yield default wall alignment if the other legal lane has fewer old cells.
        """
        rows = self._current_row_states(observation, current)
        if rows is not None:
            left_action = turn_action(self._heading, "left")
            right_action = turn_action(self._heading, "right")
            alignment_action = next(
                (
                    action for action in (left_action, right_action)
                    if (
                        current[0] + ACTION_DELTAS[action][0],
                        current[1] + ACTION_DELTAS[action][1],
                    ) == alignment_target
                ),
                None,
            )
            if alignment_action is left_action:
                preferred_side, other_side = "left", "right"
            elif alignment_action is right_action:
                preferred_side, other_side = "right", "left"
            else:
                preferred_side = other_side = ""

            if (
                preferred_side
                and self._has_legal_lower_count_side_candidate(
                    observation, current, other_side, rows, rows[preferred_side]
                )
            ):
                self._away_initial_alignment_overrides += 1
                return False

        return super()._allow_initial_alignment(
            observation, current, alignment_target
        )

    def _choose_frontier_candidate(
        self,
        observation: AgentObservation,
        current: Position,
        candidates: list[tuple[Action, Position]],
    ) -> tuple[Action, Position]:
        if not candidates:
            raise ValueError("Away requires at least one local candidate")

        rows = self._current_row_states(observation, current)
        if rows is None:
            return super()._choose_frontier_candidate(
                observation, current, candidates
            )

        left_action = turn_action(self._heading, "left")
        right_action = turn_action(self._heading, "right")
        row_for_action = {
            self._heading: "front",
            left_action: "left",
            right_action: "right",
        }
        scored_candidates = [
            item for item in candidates
            if item[0] in row_for_action
        ]

        # Backward candidates are deliberately not assigned a row score. They
        # remain the final fallback when no legal F/L/R candidate exists.
        # Among legal F/L/R candidates, the row with the fewest previously
        # explored FREE cells has the highest priority. Keep only candidates
        # tied for the minimum count; ExploreEdge resolves that tie using its
        # original wall-contact, explored-boundary, straight, and handedness
        # rules. If all scored rows tie, pass the complete original candidate
        # list through unchanged.
        if scored_candidates:
            minimum_count = min(
                rows[row_for_action[action]] for action, _ in scored_candidates
            )
            best_candidates = [
                item for item in scored_candidates
                if rows[row_for_action[item[0]]] == minimum_count
            ]
            if len(best_candidates) < len(scored_candidates):
                self._away_priority_overrides += 1
                candidates = best_candidates

        return super()._choose_frontier_candidate(
            observation, current, candidates
        )

    def get_config(self) -> dict[str, object]:
        config = super().get_config()
        config.update(
            algorithm=self.name,
            version=self.VERSION,
            row_detection=(
                "every_local_exploration_decision; front_ray_at_lateral_offset_0_and_forward_distance_ge_1; "
                "complete_left_and_right_parallel_rows_at_lateral_offsets_plus_minus_1; "
                "side_rows_include_cells_ahead_of_and_behind_current_position; "
                "lazy_only_when_local_exploration_hook_is_reached; skip_reserved_bfs_routes"
            ),
            explored_cell_definition=(
                "ExploreEdge_previous_known_free_footprint_plus_known_free_pruned_cells"
            ),
            row_priority=(
                "fewer_explored_free_cells_outranks_more; "
                "minimum_count_candidates_only; equal_minimum_counts_delegate_to_ExploreEdge"
            ),
            initial_approach_rule=(
                "yield_straight_or_default_wall_alignment_only_when_a_legal_side_lane_has_fewer_explored_free_cells"
            ),
            backtracking="inherited_cut_dfs_shortest_known_map_backtracking",
            dead_end_and_corner_policy=(
                "use_only_known_free_legal_candidates; choose alternate legal side when preferred side is blocked; "
                "inherit_cut_dfs_bfs_backtracking_when_no_new_local_branch_exists"
            ),
            fallback_detection="disabled_after_edge_fallback_activation",
            fallback_navigation="inherited_edge_outer_perimeter_cruise_unchanged",
            bfs_navigation_detection="disabled_during_active_stack_or_frontier_routes_and_evacuation; resumed_at_target_branchpoint",
            away_detection_steps=self._away_detection_steps,
            away_priority_overrides=self._away_priority_overrides,
            away_initial_straight_overrides=self._away_initial_straight_overrides,
            away_initial_alignment_overrides=self._away_initial_alignment_overrides,
            away_last_row_states=self._away_last_row_states,
        )
        return config
