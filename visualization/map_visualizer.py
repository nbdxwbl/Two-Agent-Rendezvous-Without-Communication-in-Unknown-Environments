"""Stable PNG visualization for binary grid maps.

This module uses Matplotlib's non-interactive Agg canvas directly. It saves
PNG files without calling pyplot.show(), avoiding PyCharm's InterAgg
tostring_rgb compatibility issue.
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from maps.grid_map import GridMap
from maps.base_map import Position
from simulation.position_validator import validate_position


def save_map_preview(
    grid_map: GridMap,
    output_path: str | Path,
    *,
    positions: Mapping[str, Sequence[int]] | None = None,
    title: str | None = None,
    show_grid: bool = True,
    dpi: int = 180,
) -> Path:
    """Render a GridMap to PNG and return the saved path.

    Optional positions are drawn as labeled start markers, e.g.
    positions={"A": (1, 1), "B": (5, 4)}.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    width, height = grid_map.width, grid_map.height
    figsize = (
        max(6.0, min(16.0, width * 0.38)),
        max(4.0, min(12.0, height * 0.38)),
    )

    figure = Figure(figsize=figsize, dpi=dpi, constrained_layout=True)
    canvas = FigureCanvasAgg(figure)
    axes = figure.add_subplot(111)

    color_map = ListedColormap(["#F2F4F7", "#303846"])
    axes.imshow(
        grid_map.grid,
        cmap=color_map,
        vmin=0,
        vmax=1,
        interpolation="nearest",
        origin="upper",
    )

    axes.set_title(title or f"Grid map: {width} x {height}")
    axes.set_xlabel("x (column)")
    axes.set_ylabel("y (row)")
    axes.set_xlim(-0.5, width - 0.5)
    axes.set_ylim(height - 0.5, -0.5)

    if show_grid and width * height <= 2500:
        axes.set_xticks(np.arange(-0.5, width, 1), minor=True)
        axes.set_yticks(np.arange(-0.5, height, 1), minor=True)
        axes.grid(which="minor", color="#C8CDD4", linewidth=0.45)
        axes.tick_params(which="minor", bottom=False, left=False)

    legend_handles = [
        Patch(facecolor="#F2F4F7", edgecolor="#AEB5BF", label="Free cell"),
        Patch(facecolor="#303846", label="Blocked cell"),
    ]

    marker_styles = ["o", "s", "^", "D"]
    marker_colors = ["#D9485F", "#1677C8", "#168A55", "#A35CC7"]

    if positions:
        for index, (label, raw_position) in enumerate(positions.items()):
            position = validate_position(
                grid_map,
                raw_position,
                name=f"visualization position {label}",
            )
            color = marker_colors[index % len(marker_colors)]
            marker = marker_styles[index % len(marker_styles)]
            axes.scatter(
                position[0],
                position[1],
                s=115,
                c=color,
                marker=marker,
                edgecolors="white",
                linewidths=1.1,
                zorder=5,
            )
            axes.annotate(
                f"{label} {position}",
                (position[0], position[1]),
                xytext=(6, 7),
                textcoords="offset points",
                fontsize=8,
                color=color,
                weight="bold",
            )
            legend_handles.append(
                Line2D(
                    [0], [0],
                    marker=marker,
                    color="none",
                    markerfacecolor=color,
                    markeredgecolor="white",
                    markersize=9,
                    label=f"Start {label}",
                )
            )

    axes.legend(handles=legend_handles, loc="upper right")
    canvas.print_png(str(path))
    figure.clear()
    return path
