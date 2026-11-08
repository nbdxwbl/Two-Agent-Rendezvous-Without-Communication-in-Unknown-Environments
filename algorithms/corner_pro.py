"""Corner with global nearest-branch return on the private physical free map."""
from algorithms.corner import Corner
from algorithms.directional_search import known_map_bfs_tree, reconstruct_known_map_path

class CornerPro(Corner):
    name = 'corner_pro'
    VERSION = '1.0'

    def select_action(self, observation):
        self._physical_observation = observation
        return super().select_action(observation)

    def _select_backtrack_action(self, observation, current):
        raw = self._physical_observation
        parent, _, order = known_map_bfs_tree(raw, current, self._heading, self.handedness)
        # Exploration targets still honor pruning; transit uses physical FREE.
        for target in order:
            if target == current or not raw.has_visited(target):
                continue
            if not self._has_pending_known_branch(observation, target):
                continue
            path = reconstruct_known_map_path(parent, target)
            self._start_route(target, 'branch', path, raw)
            return self._advance_route(observation)
        return super()._select_backtrack_action(observation, current)

    def _advance_route(self, observation):
        if self._route_kind == 'branch':
            return super()._advance_route(self._physical_observation)
        return super()._advance_route(observation)

    def get_config(self):
        config = super().get_config()
        config.update(backtracking='nearest_global_pending_branch',
                      return_navigation='private_physical_free_including_pruned_transit')
        return config
