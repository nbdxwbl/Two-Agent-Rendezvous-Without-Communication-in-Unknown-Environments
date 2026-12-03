import unittest
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
from matplotlib.figure import Figure

from dual_agent_viewer.data import ExperimentReader, ExperimentData
from dual_agent_viewer.renderer import MapRenderer
from dual_agent_viewer.state import ReplayController, ReplayState

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / 'sample_data' / '0f2a1559ea7ba55a'


class RendererLayoutTests(unittest.TestCase):
    def setUp(self):
        self.reader = ExperimentReader(SAMPLE)
        self.data = ExperimentData(self.reader.run_dir, self.reader.metadata,
                                   self.reader.summary, self.reader.grid,
                                   self.reader.steps_path, self.reader.map_path)
        self.state = ReplayController(self.reader).seek(10)

    def tearDown(self):
        self.reader.close()

    def test_three_view_ticks_are_sparse(self):
        fig = Figure(figsize=(16, 7), dpi=100)
        renderer = MapRenderer(fig, self.data, view='all')
        for ax in renderer.axes:
            self.assertLessEqual(len(ax.get_xticks()), 7)
            self.assertLessEqual(len(ax.get_yticks()), 7)

    def test_routes_have_no_gold_underlay(self):
        fig = Figure(figsize=(10, 8), dpi=100)
        renderer = MapRenderer(fig, self.data, view='global')
        self.assertEqual(len(renderer.routes['global']), 2)
        colors = [line.get_color() for line in renderer.routes['global']]
        self.assertEqual(colors, ['#C91E3A', '#006FC9'])

    def test_agent_markers_are_smaller_than_one_cell(self):
        fig = Figure(figsize=(10, 8), dpi=100)
        renderer = MapRenderer(fig, self.data, view='global')
        a, b = renderer.markers['global']
        self.assertLessEqual(a.radius * 2, 0.7)
        self.assertLessEqual(b.get_width(), 0.7)
        self.assertLessEqual(a.get_linewidth(), 0.8)
        self.assertLessEqual(b.get_linewidth(), 0.8)

    def test_private_b_view_hides_agent_a_route_and_marker(self):
        fig = Figure(figsize=(8, 8), dpi=100)
        renderer = MapRenderer(fig, self.data, view='b')
        renderer.update(self.state)
        a_line, b_line = renderer.routes['b']
        marker_a, marker_b = renderer.markers['b']
        self.assertFalse(a_line.get_visible())
        self.assertTrue(b_line.get_visible())
        self.assertFalse(marker_a.get_visible())
        self.assertTrue(marker_b.get_visible())

    def test_private_a_view_hides_agent_b_route_and_marker(self):
        fig = Figure(figsize=(8, 8), dpi=100)
        renderer = MapRenderer(fig, self.data, view='a')
        renderer.update(self.state)
        a_line, b_line = renderer.routes['a']
        marker_a, marker_b = renderer.markers['a']
        self.assertTrue(a_line.get_visible())
        self.assertFalse(b_line.get_visible())
        self.assertTrue(marker_a.get_visible())
        self.assertFalse(marker_b.get_visible())


    def test_private_views_auto_fit_as_exploration_grows(self):
        fig = Figure(figsize=(16, 7), dpi=100)
        renderer = MapRenderer(fig, self.data, view='all')
        state = ReplayState.empty(self.data.height, self.data.width)
        state.known_a[10, 10] = 0
        state.known_b[20, 20] = 0
        renderer.update(state)
        a_before = renderer.images['a'].axes.get_xlim()
        b_before = renderer.images['b'].axes.get_xlim()

        state.known_a[100, 110] = 0
        state.known_b[120, 130] = 0
        renderer.update(state)
        a_after = renderer.images['a'].axes.get_xlim()
        b_after = renderer.images['b'].axes.get_xlim()

        self.assertNotEqual(a_before, a_after)
        self.assertNotEqual(b_before, b_after)
        self.assertLess(a_after[0], a_before[0])
        self.assertGreater(a_after[1], a_before[1])
        self.assertLess(b_after[0], b_before[0])
        self.assertGreater(b_after[1], b_before[1])

    def test_blue_marker_is_centered_on_grid_coordinate(self):
        fig = Figure(figsize=(8, 8), dpi=100)
        renderer = MapRenderer(fig, self.data, view='global')
        marker_b = renderer.markers['global'][1]
        renderer._set_marker(marker_b, (10, 12))
        x, y = marker_b.get_xy()
        self.assertAlmostEqual(x + marker_b.get_width() / 2, 10.0)
        self.assertAlmostEqual(y + marker_b.get_height() / 2, 12.0)


if __name__ == '__main__':
    unittest.main()
