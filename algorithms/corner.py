"""Private-map bottom-right fallback after cut_short_dfs first returns WAIT."""
from algorithms.cut_short_dfs import CutShortDFS
from algorithms.directional_search import known_map_bfs_tree, reconstruct_known_map_path, action_between
from simulation.records import Action, CellState

class Corner(CutShortDFS):
    name = 'corner'
    VERSION = '1.0'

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
        if not self._corner_active:
            action = super().select_action(observation)
            if action is not Action.WAIT:
                return action
            self._corner_active = True
            # Use the original private map: pruning is not a physical wall.
            parent, _, order = known_map_bfs_tree(
                observation, observation.position, self._heading, self.handedness)
            # Grid y increases downwards: bottommost row, then rightmost cell.
            self._corner_target = max(order, key=lambda p: (p[1], p[0]))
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

    def get_config(self):
        config = super().get_config()
        config.update(algorithm=self.name, version=self.VERSION,
                      corner_active=self._corner_active, corner_target=self._corner_target,
                      corner_arrived=self._corner_arrived,
                      corner_rule='reachable_known_free_max_y_then_max_x_fixed_at_first_wait')
        return config
