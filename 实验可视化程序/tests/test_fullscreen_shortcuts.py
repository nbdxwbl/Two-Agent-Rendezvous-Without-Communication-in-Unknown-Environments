import ast
from pathlib import Path
import unittest

APP_SOURCE = Path(__file__).resolve().parents[1] / "dual_agent_viewer" / "app.py"


class FullscreenShortcutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP_SOURCE.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def test_fullscreen_window_binds_left_right_and_space(self):
        for pattern in ('win.bind("<Left>"', 'win.bind("<Right>"', 'win.bind("<space>"'):
            self.assertIn(pattern, self.source)

    def test_canvas_also_binds_left_right_and_space(self):
        for pattern in ('canvas_widget.bind("<Left>"', 'canvas_widget.bind("<Right>"', 'canvas_widget.bind("<space>"'):
            self.assertIn(pattern, self.source)

    def test_fullscreen_shortcuts_use_shared_replay_controls(self):
        names = {node.name for node in ast.walk(self.tree) if isinstance(node, ast.FunctionDef)}
        self.assertIn("_fullscreen_step", names)
        self.assertIn("_fullscreen_toggle_play", names)
        self.assertIn('return "break"', self.source)


if __name__ == "__main__":
    unittest.main()
