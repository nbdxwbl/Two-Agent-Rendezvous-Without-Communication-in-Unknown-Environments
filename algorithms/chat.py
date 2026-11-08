"""Private-map certification followed by a common compass rendezvous point."""
from collections import deque
from algorithms.base_algorithm import BaseAlgorithm
from algorithms.corner_pro import CornerPro
from algorithms.directional_search import relative_action_order, ACTION_DELTAS, action_between, normalize_heading
from simulation.records import Action, CellState

class Chat(BaseAlgorithm):
    """Bounded CornerPro scouting, complete-map certification, fixed corner gathering.

    No identity, peer position, shared map, true size or coordinate offset is used.
    Each agent can transition independently; common compass orientation suffices.
    """
    name = 'chat'
    VERSION = '2.0'

    def __init__(self, handedness='left', initial_heading='up', scout_steps=256):
        if isinstance(scout_steps, bool) or not isinstance(scout_steps, int) or scout_steps < 0:
            raise ValueError('scout_steps must be a non-negative integer')
        self.handedness = handedness
        self.initial_heading = normalize_heading(initial_heading)
        self.scout_steps = scout_steps
        self._scout = CornerPro(handedness, initial_heading)
        self.reset()

    def reset(self, seed=None):
        self._scout.reset(seed=seed)
        self._heading = self.initial_heading
        self._phase = 'scout'
        self._route = deque()
        self._plans = 0
        self._certified = False
        self._corner_target = None
        self._certified_cells = 0

    def _plan(self, observation):
        # Full physical known map: virtual pruning must not hide frontiers.
        start = observation.position
        queue = deque([start])
        parent = {start: None}
        order = []
        target = None
        deltas = [ACTION_DELTAS[a] for a in relative_action_order(self._heading, self.handedness)]
        state = observation.known_state
        while queue:
            current = queue.popleft()
            order.append(current)
            frontier = False
            for dx, dy in deltas:
                neighbor = (current[0]+dx, current[1]+dy)
                cell_state = state(neighbor)
                if cell_state is None or cell_state is CellState.UNKNOWN:
                    frontier = True
                elif cell_state is CellState.FREE and neighbor not in parent:
                    parent[neighbor] = current
                    queue.append(neighbor)
            if frontier:
                target = current
                break  # First frontier is nearest in the known free graph.
        if target is None:
            # No unknown neighbor anywhere reachable: the entire real component
            # is known. Translation of local coordinates preserves this ordering.
            self._certified = True
            self._certified_cells = len(order)
            self._phase = 'gather'
            target = max(order, key=lambda p:(p[1],p[0]))
            self._corner_target = target
        path = [target]
        while parent[path[-1]] is not None:
            path.append(parent[path[-1]])
        path.reverse()
        self._route = deque(path[1:])
        self._plans += 1

    def select_action(self, observation):
        if self._phase == 'scout':
            if observation.step < self.scout_steps:
                action = self._scout.select_action(observation)
                if not self._scout._corner_active and action is not Action.WAIT:
                    self._heading = action
                    return action
            self._phase = 'certify'
        current = observation.position
        if self._phase == 'wait':
            return Action.WAIT
        if self._route and self._route[0] == current:
            self._route.popleft()
        if self._route:
            target = self._route[0]
            if abs(target[0]-current[0])+abs(target[1]-current[1]) != 1 or observation.known_state(target) is not CellState.FREE:
                self._route.clear()
                self._certified = False
                self._phase = 'certify'
        if not self._route:
            if self._phase == 'gather' and current == self._corner_target:
                self._phase = 'wait'
                return Action.WAIT
            self._plan(observation)
        if not self._route:
            if self._certified:
                self._phase = 'wait'
            return Action.WAIT
        self._heading = action_between(current, self._route[0])
        return self._heading

    @property
    def is_complete(self):
        return self._phase == 'wait'

    def get_config(self):
        return dict(version=self.VERSION, handedness=self.handedness,
                    initial_heading=self.initial_heading.value, scout_steps=self.scout_steps,
                    phase=self._phase, map_certified=self._certified,
                    certified_free_cells=self._certified_cells, corner_target=self._corner_target,
                    navigation_plans=self._plans,
                    information_scope='private_map_own_position_heading_and_round_only')
