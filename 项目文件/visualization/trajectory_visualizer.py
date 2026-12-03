"""Optional live debugging view for an in-progress simulation.

Completed experiment playback is handled by the independent DualAgentViewer
application. This module intentionally does not create GIFs or load saved runs.
"""

from __future__ import annotations

import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib import patheffects as path_effects

from maps.base_map import Position
from maps.grid_map import GridMap
from simulation.records import CellState, StepRecord


_AGENT_A_COLOR = "#D9485F"
_AGENT_B_COLOR = "#1677C8"
_AGENT_A_FILL = "#FCE4E4"
_AGENT_B_FILL = "#E1EEFF"
_SHARED_EXPLORED_FILL = "#E9D5FF"
_ROUTE_OUTLINE_COLOR = "#202733"
_KNOWLEDGE_CMAP = ListedColormap(["#D8DEE9", "#F7F9FC", "#343A46"])
_TRUTH_CMAP = ListedColormap(["#F7F9FC", "#343A46"])


def _knowledge_array(grid_map: GridMap, known: dict[Position, CellState]) -> np.ndarray:
    array = np.full(
        (grid_map.height, grid_map.width), int(CellState.UNKNOWN), dtype=np.int8
    )
    for (x, y), state in known.items():
        if 0 <= x < grid_map.width and 0 <= y < grid_map.height:
            array[y, x] = int(state)
    return array


def _add_exploration_overlay(
    axes,
    *,
    known_a: dict[Position, CellState],
    known_b: dict[Position, CellState],
    panel_agent: str | None,
) -> None:
    """Tint explored free cells without obscuring obstacles or agent markers."""
    cells_a = {p for p, state in known_a.items() if state is CellState.FREE}
    cells_b = {p for p, state in known_b.items() if state is CellState.FREE}

    if panel_agent == "A":
        colored_cells = [(p, _AGENT_A_FILL) for p in cells_a]
    elif panel_agent == "B":
        colored_cells = [(p, _AGENT_B_FILL) for p in cells_b]
    else:
        shared = cells_a & cells_b
        colored_cells = (
            [(p, _AGENT_A_FILL) for p in cells_a - shared]
            + [(p, _AGENT_B_FILL) for p in cells_b - shared]
            + [(p, _SHARED_EXPLORED_FILL) for p in shared]
        )

    for (x, y), fill in colored_cells:
        axes.add_patch(Rectangle(
            (x - 0.5, y - 0.5), 1, 1,
            facecolor=fill, edgecolor="none", alpha=0.82, zorder=1.2,
        ))


def _draw_map_axes(
    axes,
    grid_map: GridMap,
    *,
    title: str,
    known: dict[Position, CellState] | None,
    known_a: dict[Position, CellState],
    known_b: dict[Position, CellState],
    panel_agent: str | None,
    trajectory_a: list[Position],
    trajectory_b: list[Position],
    position_a: Position,
    position_b: Position,
    step: int,
    status: str,
) -> None:
    axes.clear()
    if known is None:
        axes.imshow(
            grid_map.grid, cmap=_TRUTH_CMAP, vmin=0, vmax=1,
            interpolation="nearest", origin="upper", zorder=0,
        )
    else:
        axes.imshow(
            _knowledge_array(grid_map, known), cmap=_KNOWLEDGE_CMAP,
            vmin=-1, vmax=1, interpolation="nearest", origin="upper", zorder=0,
        )
        # Show observed out-of-map cells with the ordinary wall appearance.
        # Ground-truth bounds here are renderer-only, never policy inputs.
        for (x, y), state in known.items():
            if state is CellState.OBSTACLE and not grid_map.is_in_bounds((x, y)):
                axes.add_patch(Rectangle(
                    (x - 0.5, y - 0.5), 1, 1,
                    facecolor="#343A46", edgecolor="none", zorder=0,
                ))

    _add_exploration_overlay(
        axes, known_a=known_a, known_b=known_b, panel_agent=panel_agent
    )

    for trajectory, color, label in (
        (trajectory_a, _AGENT_A_COLOR, "A trajectory"),
        (trajectory_b, _AGENT_B_COLOR, "B trajectory"),
    ):
        if trajectory:
            x_values = [point[0] for point in trajectory]
            y_values = [point[1] for point in trajectory]
            axes.plot(
                x_values, y_values, color=_ROUTE_OUTLINE_COLOR,
                linewidth=4.2, alpha=0.95, solid_capstyle="round",
                solid_joinstyle="round", zorder=4.5,
            )
            axes.plot(
                x_values, y_values, color=color, linewidth=2.5, alpha=1.0,
                solid_capstyle="round", solid_joinstyle="round",
                label=label, zorder=5,
            )

    axes.scatter(
        *position_a, s=100, c=_AGENT_A_COLOR, edgecolors="#FFFFFF",
        linewidths=2.2, label="Agent A", zorder=7,
        path_effects=[path_effects.withStroke(linewidth=3.8, foreground="#202733")],
    )
    axes.scatter(
        *position_b, s=100, c=_AGENT_B_COLOR, edgecolors="#FFFFFF",
        linewidths=2.2, label="Agent B", zorder=7,
        path_effects=[path_effects.withStroke(linewidth=3.8, foreground="#202733")],
    )
    axes.set_title(f"{title}\nStep {step} | {status}", fontsize=9)
    axes.set_xlim(-1.2, grid_map.width - 0.3)
    axes.set_ylim(grid_map.height - 0.3, -1.2)
    axes.set_aspect("equal")
    axes.set_xticks(
        range(grid_map.width) if grid_map.width <= 30
        else np.linspace(0, grid_map.width - 1, 8, dtype=int)
    )
    axes.set_yticks(
        range(grid_map.height) if grid_map.height <= 30
        else np.linspace(0, grid_map.height - 1, 8, dtype=int)
    )
    if grid_map.width * grid_map.height <= 1600:
        axes.set_xticks(np.arange(-0.5, grid_map.width, 1), minor=True)
        axes.set_yticks(np.arange(-0.5, grid_map.height, 1), minor=True)
        axes.grid(which="minor", color="#B8C0CC", linewidth=0.35, zorder=3)
        axes.tick_params(which="minor", bottom=False, left=False)
    axes.tick_params(labelsize=6)
    axes.legend(loc="upper right", fontsize=6, framealpha=0.88)


def _draw_frame(figure: Figure, axes, grid_map: GridMap, record: StepRecord, simulator) -> None:
    agent_a, agent_b = simulator.agent_a, simulator.agent_b
    if agent_a is None or agent_b is None:
        return
    common = {
        "grid_map": grid_map,
        "known_a": dict(agent_a.known_map),
        "known_b": dict(agent_b.known_map),
        "trajectory_a": list(agent_a.trajectory),
        "trajectory_b": list(agent_b.trajectory),
        "position_a": record.position_a_after,
        "position_b": record.position_b_after,
        "step": record.step,
        "status": record.status.value,
    }
    _draw_map_axes(
        axes[0], title="Ground truth (researcher view)", known=None,
        panel_agent=None, **common,
    )
    _draw_map_axes(
        axes[1], title="Agent A private map", known=common["known_a"],
        panel_agent="A", **common,
    )
    _draw_map_axes(
        axes[2], title="Agent B private map", known=common["known_b"],
        panel_agent="B", **common,
    )
    figure.suptitle("Dual-Agent Rendezvous Simulation", fontsize=12, fontweight="bold")
    figure.tight_layout(rect=(0, 0, 1, 0.93))


class LiveSimulationViewer:
    """Optional live debugging monitor; completed-run replay uses DualAgentViewer."""

    def __init__(self, grid_map: GridMap, *, interval_ms: int = 180):
        if interval_ms < 0:
            raise ValueError("interval_ms cannot be negative.")
        import matplotlib.pyplot as plt

        self._plt = plt
        self.grid_map = grid_map
        self.interval_ms = interval_ms
        self.figure, self.axes = plt.subplots(1, 3, figsize=(14, 5))
        plt.ion()
        plt.show(block=False)

    def update(self, simulator, record: StepRecord) -> None:
        _draw_frame(self.figure, self.axes, self.grid_map, record, simulator)
        self.figure.canvas.draw_idle()
        self.figure.canvas.flush_events()
        if self.interval_ms:
            self._plt.pause(self.interval_ms / 1000.0)

    def close(self) -> None:
        self._plt.ioff()
        self._plt.close(self.figure)
