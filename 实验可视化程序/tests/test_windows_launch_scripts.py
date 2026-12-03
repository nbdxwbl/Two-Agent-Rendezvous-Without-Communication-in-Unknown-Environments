from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class WindowsLaunchScriptTests(unittest.TestCase):
    def read(self, name):
        return (ROOT / name).read_text(encoding="utf-8-sig")

    def test_setup_does_not_require_activate_bat(self):
        text = self.read("setup_windows.bat").lower()
        self.assertNotIn("activate.bat", text)
        self.assertIn("scripts\\python.exe", text)
        self.assertIn("-m pip install -r", text)

    def test_build_does_not_require_activate_bat(self):
        text = self.read("build_windows_exe.bat").lower()
        self.assertNotIn("activate.bat", text)
        self.assertIn("-m pyinstaller", text)

    def test_run_auto_repairs_environment_and_keeps_errors_visible(self):
        text = self.read("run_windows.bat").lower()
        self.assertIn("setup_windows.bat", text)
        self.assertIn("python.exe", text)
        self.assertIn("pause", text)

    def test_source_shortcut_does_not_require_exe(self):
        text = self.read("create_desktop_shortcut.bat").lower()
        self.assertIn("-targetpath", text)
        self.assertIn("run_windows.bat", text)
        self.assertNotIn("dist\\dualagentexperimentworkbench.exe", text)

if __name__ == "__main__":
    unittest.main()
