"""Regression tests for independently optional SciPy imports."""

import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_numpy_and_numba_remain_available_when_scipy_is_missing():
    script = r"""
import builtins
real_import = builtins.__import__
def without_scipy(name, *args, **kwargs):
    if name == "scipy" or name.startswith("scipy."):
        raise ImportError("simulated optional SciPy absence")
    return real_import(name, *args, **kwargs)
builtins.__import__ = without_scipy

import algorithms.edge as edge
import algorithms.cut_dfs as cut

assert edge._np is not None, "Edge must retain NumPy when SciPy is absent"
assert cut._np is not None, "CutDFS must retain NumPy when SciPy is absent"
assert edge._scipy_label is None
assert edge._binary_dilation is None
assert edge._binary_propagation is None
assert cut._scipy_label is None

# Numba is an independent optional dependency too. When installed, it must
# remain enabled even if SciPy cannot be imported.
try:
    import numba  # noqa: F401
except ImportError:
    assert edge._njit is None
    assert cut._njit is None
else:
    assert edge._njit is not None
    assert cut._njit is not None

print("optional dependency isolation OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "optional dependency isolation OK" in completed.stdout
