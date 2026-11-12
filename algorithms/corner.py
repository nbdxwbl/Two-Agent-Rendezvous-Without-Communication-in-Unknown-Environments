"""Private-map corner fallback with global shortest return to pending branches."""
from algorithms.cut_dfs import CutDFS
from algorithms.directional_search import (
    action_between,
    known_map_bfs_tree,
    reconstruct_known_map_path,
)
from simulation.records import Action, CellState


class Corner(CutDFS):
    name = "corner"
    VERSION = "1.1"

    def reset(self, seed=None):
        super().reset(seed=seed)
        self._corner_active = False
        self._corner_target = None
        self._corner_path = []
        self._corner_arrived = False

    @property
    def is_complete(self):
        return self._corner_arrived

    def select_action(self, observation):
        self._physical_observation = observation
        if not self._corner_active:
            action = super().select_action(observation)
            if action is not Action.WAIT:
                return action
            self._corner_active = True
            # Use the original private map: pruning is not a physical wall.
            parent, _, order = known_map_bfs_tree(
                observation, observation.position, self._heading, self.handedness)
            # Grid y increases downwards: bottommost row, then rightmost cell.
            eligible_targets = [p for p in order if p not in self._pruned_cells]
            if not eligible_targets:
                self._corner_arrived = True
                return Action.WAIT
            self._corner_target = max(eligible_targets, key=lambda p: (p[1], p[0]))
            self._corner_path = reconstruct_known_map_path(parent, self._corner_target)
        current = observation.position
        if current == self._corner_target:
            self._corner_arrived = True
            return Action.WAIT
        path = self._corner_path
        if current in path:
            path = path[path.index(current):]
        else:
            path = []
        if len(path) < 2 or observation.known_state(path[1]) is not CellState.FREE:
            parent, _, _ = known_map_bfs_tree(
                observation, current, self._heading, self.handedness)
            path = reconstruct_known_map_path(parent, self._corner_target) or []
        self._corner_path = path
        if len(path) < 2:
            return Action.WAIT
        self._heading = action_between(current, path[1])
        return self._heading

    def _select_backtrack_action(self, observation, current):
        raw = self._physical_observation
        parent, _, order = known_map_bfs_tree(
            raw, current, self._heading, self.handedness)
        # Exploration targets still honor pruning; transit uses physical FREE.
        for target in order:
            if (
                target == current
                or target in self._pruned_cells
                or not raw.has_visited(target)
            ):
                continue
            if not self._has_pending_known_branch(observation, target):
                continue
            path = reconstruct_known_map_path(parent, target)
            self._start_route(target, "branch", path, raw)
            return self._advance_route(observation)
        return super()._select_backtrack_action(observation, current)

    def _advance_route(self, observation):
        if self._route_kind == "branch":
            return super()._advance_route(self._physical_observation)
        return super()._advance_route(observation)

    def get_config(self):
        config = super().get_config()
        config.update(
            algorithm=self.name,
            version=self.VERSION,
            backtracking="nearest_global_pending_branch",
            return_navigation="private_physical_free_including_pruned_transit",
            corner_active=self._corner_active,
            corner_target=self._corner_target,
            corner_arrived=self._corner_arrived,
            corner_rule="reachable_known_free_max_y_then_max_x_fixed_at_first_wait",
        )
        return config
