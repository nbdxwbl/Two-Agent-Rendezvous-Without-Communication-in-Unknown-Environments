"""Regression tests for the completion-time exterior flood fallback only."""
from collections import Counter
from types import SimpleNamespace
import random
import unittest
from unittest.mock import patch

from tests.heading_helpers import with_heading

from algorithms.cut_dfs import CutDFS
from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.directional_search import ACTION_DELTAS
from simulation.records import Action, CellState, ObservationCell


def observation(free, position):
    # A wall shell, but deliberately no BOUNDARY sensor markers.
    states = {n: CellState.OBSTACLE for p in free for n in Edge._neighbors(p)}
    states.update({p: CellState.FREE for p in free})
    return SimpleNamespace(
        position=position, known_cells=tuple(ObservationCell(p, s) for p,s in states.items()),
        known_state=states.get, known_free_cells=tuple(free), visited_cells=tuple(free),
        has_visited=lambda p: p in free, known_map_version=len(states),
    )


def step(p, action):
    dx,dy = ACTION_DELTAS.get(action, (0,0))
    return p[0]+dx,p[1]+dy


class ExteriorFallbackTests(unittest.TestCase):
    def check_shape(self, free):
        start = min(free)
        left, right = Edge(handedness='left'), Edge(handedness='right')
        obs = observation(free, start)
        for policy in (left,right):
            policy._prepare_outer_cycle(obs)
        cycle = left._edge_cycle
        self.assertEqual(right._edge_cycle, cycle[::-1])
        self.assertTrue(cycle)
        exposed = {p for p in free if any(n in left._edge_exterior for n in Edge._neighbors(p))}
        self.assertTrue(exposed <= set(cycle))
        if len(free) > 1:
            for p,q in zip(cycle, cycle[1:]+cycle[:1]):
                self.assertEqual(abs(p[0]-q[0])+abs(p[1]-q[1]), 1)
            for hand in ('left','right'):
                policy = Edge(handedness=hand)
                policy._edge_active = policy._edge_following = True
                p = cycle[0]
                walked = []
                for _ in range(2*len(cycle)):
                    walked.append(p)
                    p = step(p, policy.select_action(observation(free,p)))
                    self.assertIn(p,free)
                self.assertEqual(walked[:len(cycle)], walked[len(cycle):])
                self.assertEqual(Counter(walked[:len(cycle)]),Counter(cycle))

    def test_concavities_branches_and_internal_island(self):
        shapes = [
            {(x,y) for x in range(7) for y in range(7)}-{(3,3)},
            {(x,y) for x in range(7) for y in range(7) if x<2 or x>4 or y>4},
            {(x,2) for x in range(9)} | {(4,y) for y in range(6)},
            {(x,y) for x in range(3) for y in range(3)} |
            {(x,y) for x in range(5,8) for y in range(3)} | {(3,1),(4,1)},
        ]
        for shape in shapes:
            self.check_shape(shape)
        policy=Edge()
        policy._prepare_outer_cycle(observation(shapes[0], (0,0)))
        self.assertNotIn((3,2),policy._edge_cycle)  # do not circle the interior island

    def test_generated_connected_shapes(self):
        rng=random.Random(20261114)
        for _ in range(150):
            free={(0,0)}
            for _ in range(80):
                p=rng.choice(sorted(free))
                free.add(rng.choice(list(Edge._neighbors(p))))
            self.check_shape(free)

    def test_both_policies_meet_without_boundary_markers(self):
        free={(x,y) for x in range(9) for y in range(9)}-{(4,4)}
        for cls in (Edge,ExploreEdge):
            for heading in ('up','right','down','left'):
                with patch.object(CutDFS,'select_action',return_value=Action.WAIT):
                    policies=[with_heading(cls(handedness='left'), heading),
                              with_heading(cls(handedness='right'), heading)]
                    positions=[(2,2),(6,6)]
                    for policy in policies:
                        policy._pruned_cells=set(free) # FREE pruning labels must not block transit
                    for _ in range(100):
                        positions=[step(p,policy.select_action(observation(free,p)))
                                   for p,policy in zip(positions,policies)]
                        self.assertTrue(all(p in free for p in positions))
                        a,b=positions
                        if abs(a[0]-b[0])+abs(a[1]-b[1])<=1:
                            break
                    else:
                        self.fail('opposite hands did not rendezvous')
                    self.assertTrue(all(policy._edge_active for policy in policies))

    def test_single_cell_wait_and_reset(self):
        policy=Edge()
        policy._edge_active=True
        policy._edge_following=True
        self.assertEqual(policy.select_action(observation({(0,0)},(0,0))),Action.WAIT)
        self.assertNotEqual(policy._heading,Action.WAIT)
        policy.reset()
        self.assertEqual(policy._edge_cycle,[])
        self.assertFalse(policy._edge_active)

    def test_base_exploration_is_unchanged(self):
        for cls in (Edge,ExploreEdge):
            with patch.object(CutDFS,'select_action',return_value=Action.RIGHT):
                policy=cls()
                self.assertEqual(policy.select_action(observation({(0,0),(1,0)},(0,0))),Action.RIGHT)
                self.assertFalse(policy._edge_active)
                self.assertIsNone(policy._edge_free_signature)

if __name__ == '__main__':
    unittest.main()
