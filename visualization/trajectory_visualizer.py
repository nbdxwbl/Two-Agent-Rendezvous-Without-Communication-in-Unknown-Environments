"""Live visualization, saved-run replay, and GIF export for dual-agent runs."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib import patheffects as path_effects

from maps.grid_map import GridMap
from maps.map_loader import load_movingai_map
from maps.base_map import Position
from simulation.records import CellState, StepRecord


_AGENT_A_COLOR = "#D9485F"
_AGENT_B_COLOR = "#1677C8"
_AGENT_A_FILL = "#FCE4E4"
_AGENT_B_FILL = "#E1EEFF"
_SHARED_EXPLORED_FILL = "#E9D5FF"
_ROUTE_OUTLINE_COLOR = "#202733"
_KNOWLEDGE_CMAP = ListedColormap(["#D8DEE9", "#F7F9FC", "#343A46", "#F59E0B"])
_TRUTH_CMAP = ListedColormap(["#F7F9FC", "#343A46"])


def _normalize_records(records: Iterable[StepRecord | dict]) -> list[StepRecord]:
    normalized = [
        item if isinstance(item, StepRecord) else StepRecord.from_dict(item)
        for item in records
    ]
    if not normalized:
        raise ValueError("At least one step record is required for visualization.")
    return normalized


def _frame_states(grid_map: GridMap, records: list[StepRecord]) -> list[dict]:
    known_a: dict[Position, CellState] = {}
    known_b: dict[Position, CellState] = {}
    trajectory_a: list[Position] = []
    trajectory_b: list[Position] = []
    frames: list[dict] = []

    for record in records:
        for cell in record.observation_a_after.cells:
            known_a[cell.position] = cell.state
        for cell in record.observation_b_after.cells:
            known_b[cell.position] = cell.state
        trajectory_a.append(record.position_a_after)
        trajectory_b.append(record.position_b_after)
        frames.append({
            "record": record,
            "known_a": dict(known_a),
            "known_b": dict(known_b),
            "trajectory_a": list(trajectory_a),
            "trajectory_b": list(trajectory_b),
        })
    return frames


def _knowledge_array(grid_map: GridMap, known: dict[Position, CellState]) -> np.ndarray:
    array = np.full((grid_map.height, grid_map.width), int(CellState.UNKNOWN), dtype=np.int8)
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
    """Tint explored free cells without obscuring obstacles or agent markers.

    The ground-truth panel (panel_agent=None) shows both agents' explored
    regions; cells explored by both are lavender. Private-map panels show only
    the corresponding agent's own explored region.
    """
    cells_a = {
        position for position, state in known_a.items()
        if state is CellState.FREE
    }
    cells_b = {
        position for position, state in known_b.items()
        if state is CellState.FREE
    }

    if panel_agent == "A":
        colored_cells = [(position, _AGENT_A_FILL) for position in cells_a]
    elif panel_agent == "B":
        colored_cells = [(position, _AGENT_B_FILL) for position in cells_b]
    else:
        shared = cells_a & cells_b
        only_a = cells_a - shared
        only_b = cells_b - shared
        colored_cells = (
            [(position, _AGENT_A_FILL) for position in only_a]
            + [(position, _AGENT_B_FILL) for position in only_b]
            + [(position, _SHARED_EXPLORED_FILL) for position in shared]
        )

    for (x, y), fill in colored_cells:
        axes.add_patch(Rectangle(
            (x - 0.5, y - 0.5),
            1,
            1,
            facecolor=fill,
            edgecolor="none",
            alpha=0.82,
            zorder=1.2,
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
            grid_map.grid,
            cmap=_TRUTH_CMAP,
            vmin=0,
            vmax=1,
            interpolation="nearest",
            origin="upper",
            zorder=0,
        )
    else:
        axes.imshow(
            _knowledge_array(grid_map, known),
            cmap=_KNOWLEDGE_CMAP,
            vmin=-1,
            vmax=2,
            interpolation="nearest",
            origin="upper",
            zorder=0,
        )
        boundary_positions = [
            position for position, state in known.items()
            if state is CellState.BOUNDARY
        ]
        if boundary_positions:
            axes.scatter(
                [position[0] for position in boundary_positions],
                [position[1] for position in boundary_positions],
                marker="x",
                s=24,
                c="#D97706",
                linewidths=1.2,
                label="Observed boundary",
                zorder=4,
            )

    _add_exploration_overlay(
        axes,
        known_a=known_a,
        known_b=known_b,
        panel_agent=panel_agent,
    )

    # Draw a dark underlay first, then the colored route. This keeps routes
    # legible over both pastel exploration fills and dark obstacle cells.
    for trajectory, color, label in (
        (trajectory_a, _AGENT_A_COLOR, "A trajectory"),
        (trajectory_b, _AGENT_B_COLOR, "B trajectory"),
    ):
        if trajectory:
            x_values = [point[0] for point in trajectory]
            y_values = [point[1] for point in trajectory]
            axes.plot(
                x_values,
                y_values,
                color=_ROUTE_OUTLINE_COLOR,
                linewidth=4.2,
                alpha=0.95,
                solid_capstyle="round",
                solid_joinstyle="round",
                zorder=4.5,
            )
            axes.plot(
                x_values,
                y_values,
                color=color,
                linewidth=2.5,
                alpha=1.0,
                solid_capstyle="round",
                solid_joinstyle="round",
                label=label,
                zorder=5,
            )

    axes.scatter(
        *position_a,
        s=100,
        c=_AGENT_A_COLOR,
        edgecolors="#FFFFFF",
        linewidths=2.2,
        label="Agent A",
        zorder=7,
        path_effects=[path_effects.withStroke(linewidth=3.8, foreground="#202733")],
    )
    axes.scatter(
        *position_b,
        s=100,
        c=_AGENT_B_COLOR,
        edgecolors="#FFFFFF",
        linewidths=2.2,
        label="Agent B",
        zorder=7,
        path_effects=[path_effects.withStroke(linewidth=3.8, foreground="#202733")],
    )
    axes.set_title(f"{title}\nStep {step} | {status}", fontsize=9)
    axes.set_xlim(-1.2, grid_map.width - 0.3)
    axes.set_ylim(grid_map.height - 0.3, -1.2)
    axes.set_aspect("equal")
    if grid_map.width <= 30:
        axes.set_xticks(range(grid_map.width))
    else:
        axes.set_xticks(np.linspace(0, grid_map.width - 1, 8, dtype=int))
    if grid_map.height <= 30:
        axes.set_yticks(range(grid_map.height))
    else:
        axes.set_yticks(np.linspace(0, grid_map.height - 1, 8, dtype=int))
    if grid_map.width * grid_map.height <= 1600:
        axes.set_xticks(np.arange(-0.5, grid_map.width, 1), minor=True)
        axes.set_yticks(np.arange(-0.5, grid_map.height, 1), minor=True)
        axes.grid(which="minor", color="#B8C0CC", linewidth=0.35, zorder=3)
        axes.tick_params(which="minor", bottom=False, left=False)
    axes.tick_params(labelsize=6)
    axes.legend(loc="upper right", fontsize=6, framealpha=0.88)

def _draw_frame(figure: Figure, axes, grid_map: GridMap, frame: dict) -> None:
    record: StepRecord = frame["record"]
    common = {
        "grid_map": grid_map,
        "known_a": frame["known_a"],
        "known_b": frame["known_b"],
        "trajectory_a": frame["trajectory_a"],
        "trajectory_b": frame["trajectory_b"],
        "position_a": record.position_a_after,
        "position_b": record.position_b_after,
        "step": record.step,
        "status": record.status.value,
    }
    _draw_map_axes(
        axes[0], title="Ground truth (researcher view)", known=None,
        panel_agent=None, **common
    )
    _draw_map_axes(
        axes[1], title="Agent A private map", known=frame["known_a"],
        panel_agent="A", **common
    )
    _draw_map_axes(
        axes[2], title="Agent B private map", known=frame["known_b"],
        panel_agent="B", **common
    )
    figure.suptitle("Dual-Agent Rendezvous Simulation", fontsize=12, fontweight="bold")
    figure.tight_layout(rect=(0, 0, 1, 0.93))


def create_simulation_animation(
    grid_map: GridMap,
    records: Iterable[StepRecord | dict],
    *,
    interval_ms: int = 250,
    repeat: bool = False,
    headless: bool = False,
):
    """Create and return (figure, animation) for replay or GIF export.

    Set headless=True for file export. This creates a FigureCanvasAgg directly
    and does not initialize Tk/Tcl or any interactive GUI backend.
    """
    normalized = _normalize_records(records)
    frames = _frame_states(grid_map, normalized)
    if headless:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        figure = Figure(figsize=(14, 5))
        FigureCanvasAgg(figure)
        axes = figure.subplots(1, 3)
    else:
        import matplotlib.pyplot as plt
        figure, axes = plt.subplots(1, 3, figsize=(14, 5))

    def update(index: int):
        _draw_frame(figure, axes, grid_map, frames[index])
        return axes

    animation = FuncAnimation(
        figure,
        update,
        frames=len(frames),
        interval=interval_ms,
        repeat=repeat,
        blit=False,
    )
    update(0)
    return figure, animation


def save_simulation_gif(
    grid_map: GridMap,
    records: Iterable[StepRecord | dict],
    output_path: str | Path,
    *,
    fps: int = 4,
) -> Path:
    """Export an existing run history to GIF without re-running any policy."""
    if fps <= 0:
        raise ValueError("fps must be positive.")
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure, animation = create_simulation_animation(
        grid_map, records, interval_ms=max(1, int(1000 / fps)), repeat=False,
        headless=True,
    )
    animation.save(path, writer=PillowWriter(fps=fps))
    figure.clear()
    return path


def replay_simulation(
    grid_map: GridMap,
    records: Iterable[StepRecord | dict],
    *,
    interval_ms: int = 250,
    show: bool = True,
):
    """Open an interactive history replay and return its animation object."""
    import matplotlib.pyplot as plt

    figure, animation = create_simulation_animation(
        grid_map, records, interval_ms=interval_ms, repeat=False
    )
    if show:
        plt.show()
    return figure, animation


def replay_saved_run(run_manager, run_id: str, *, interval_ms: int = 250, show: bool = True):
    """Load a saved map snapshot and replay the corresponding stored run."""
    loaded = run_manager.load_run(run_id)
    map_path = loaded["run_directory"] / "map_snapshot.map"
    grid_map = load_movingai_map(map_path)
    return replay_simulation(
        grid_map, loaded["steps"], interval_ms=interval_ms, show=show
    )


def export_saved_run_gif(run_manager, run_id: str, *, fps: int = 4, output_path=None) -> Path:
    """Export a GIF from a saved run folder."""
    loaded = run_manager.load_run(run_id)
    map_path = loaded["run_directory"] / "map_snapshot.map"
    grid_map = load_movingai_map(map_path)
    destination = (
        Path(output_path)
        if output_path is not None
        else loaded["run_directory"] / "animation.gif"
    )
    return save_simulation_gif(grid_map, loaded["steps"], destination, fps=fps)


def replay_saved_experiment(
    result_manager,
    experiment_name: str,
    condition_fingerprint: str | None = None,
    *,
    interval_ms: int = 250,
    show: bool = True,
):
    """Replay a named experiment; pass a fingerprint when the name has variants."""
    loaded = result_manager.load_experiment(experiment_name, condition_fingerprint)
    map_path = loaded["run_directory"] / "map_snapshot.map"
    grid_map = load_movingai_map(map_path)
    return replay_simulation(grid_map, loaded["steps"], interval_ms=interval_ms, show=show)


def export_saved_experiment_gif(
    result_manager,
    experiment_name: str,
    condition_fingerprint: str | None = None,
    *,
    fps: int = 4,
    output_path=None,
) -> Path:
    """Export a GIF from a named experiment without re-running its policies."""
    loaded = result_manager.load_experiment(experiment_name, condition_fingerprint)
    map_path = loaded["run_directory"] / "map_snapshot.map"
    grid_map = load_movingai_map(map_path)
    destination = (
        Path(output_path) if output_path is not None
        else loaded["run_directory"] / "animation.gif"
    )
    return save_simulation_gif(grid_map, loaded["steps"], destination, fps=fps)


class LiveSimulationViewer:
    """Interactive live monitor; pass viewer.update as Simulator.run callback."""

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
        agent_a = simulator.agent_a
        agent_b = simulator.agent_b
        if agent_a is None or agent_b is None:
            return
        frame = {
            "record": record,
            "known_a": dict(agent_a.known_map),
            "known_b": dict(agent_b.known_map),
            "trajectory_a": list(agent_a.trajectory),
            "trajectory_b": list(agent_b.trajectory),
        }
        _draw_frame(self.figure, self.axes, self.grid_map, frame)
        self.figure.canvas.draw_idle()
        self.figure.canvas.flush_events()
        if self.interval_ms:
            self._plt.pause(self.interval_ms / 1000.0)

    def close(self) -> None:
        self._plt.ioff()
        self._plt.close(self.figure)
