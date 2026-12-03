from __future__ import annotations

import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.patches import Circle, Rectangle
from matplotlib.ticker import MaxNLocator

from .data import ExperimentData
from .state import FREE, OBSTACLE, ReplayState


class MapRenderer:
    """Three-view or single-view renderer. Map annotations stay outside map cells."""

    def __init__(self, figure, data: ExperimentData, view: str = "all"):
        self.figure = figure
        self.data = data
        self.view = view
        if view == "all":
            self.axes = list(figure.subplots(1, 3))
            # Use the full canvas for maps; the color guide is available on demand
            # from the replay toolbar instead of occupying a permanent legend band.
            figure.subplots_adjust(left=0.035, right=0.985, top=0.94, bottom=0.10, wspace=0.20)
        else:
            self.axes = [figure.add_subplot(111)]
            figure.subplots_adjust(left=0.06, right=0.985, top=0.94, bottom=0.07)
        self.truth_cmap = ListedColormap(["#F7F9FC", "#303846"])
        # Light, clearly separated exploration fills; routes remain solid and unobscured.
        self.explore_cmap = ListedColormap([
            (0.0, 0.0, 0.0, 0.0),
            (0.98, 0.58, 0.66, 0.88),
            (0.48, 0.72, 0.94, 0.88),
            (0.76, 0.62, 0.88, 0.92),
        ])
        self.private_cmap_a = ListedColormap(["#D8DEE9", "#F5A7B4", "#303846", "#F59E0B"])
        self.private_cmap_b = ListedColormap(["#D8DEE9", "#91C4EF", "#303846", "#F59E0B"])
        self._init_axes()
        self.base_positions = [ax.get_position().frozen() for ax in self.axes]

    def _format_axis(self, ax, title: str) -> None:
        h, w = self.data.height, self.data.width
        ax.set_title(title, fontsize=9 if self.view == "all" else 12, fontweight="bold", pad=7)
        ax.set_xlim(-0.5, w - 0.5)
        ax.set_ylim(h - 0.5, -0.5)
        ax.set_aspect("equal", adjustable="box")
        ax.set_facecolor("#E5E9F0")
        # Never label every cell. Keep roughly 5-6 readable coordinate ticks.
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True, min_n_ticks=3))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True, min_n_ticks=3))
        ax.tick_params(axis="both", labelsize=7 if self.view == "all" else 10,
                       length=2.5, width=0.8, pad=2)
        ax.minorticks_off()
        ax.grid(False)

    def _init_axes(self):
        h, w = self.data.height, self.data.width
        views = [self.view] if self.view != "all" else ["global", "a", "b"]
        self.images = {}
        self.routes = {}
        self.markers = {}
        for ax, view in zip(self.axes, views):
            if view == "global":
                ax.imshow(self.data.grid, cmap=self.truth_cmap, vmin=0, vmax=1,
                          interpolation="nearest", origin="upper", zorder=0)
                self.images[view] = ax.imshow(np.zeros_like(self.data.grid, dtype=np.uint8),
                    cmap=self.explore_cmap, vmin=0, vmax=3, interpolation="nearest", origin="upper", zorder=1)
                self._route_pair(ax, view)
                self._markers(ax, view)
                self._format_axis(ax, "全局地图")
            elif view == "a":
                initial = np.full_like(self.data.grid, -1, dtype=np.int8)
                self.images[view] = ax.imshow(initial, cmap=self.private_cmap_a, vmin=-1, vmax=2,
                    interpolation="nearest", origin="upper", zorder=0)
                self._route_pair(ax, view); self._markers(ax, view)
                self._format_axis(ax, "A 私有视角")
            else:
                initial = np.full_like(self.data.grid, -1, dtype=np.int8)
                self.images[view] = ax.imshow(initial, cmap=self.private_cmap_b, vmin=-1, vmax=2,
                    interpolation="nearest", origin="upper", zorder=0)
                self._route_pair(ax, view); self._markers(ax, view)
                self._format_axis(ax, "B 私有视角")

    def _route_pair(self, ax, view):
        # Solid high-contrast routes only; no underlay/outline that hides explored cells.
        a_line, = ax.plot([], [], color="#C91E3A", linewidth=2.2,
                          solid_capstyle="round", solid_joinstyle="round", zorder=6)
        b_line, = ax.plot([], [], color="#006FC9", linewidth=2.2,
                          solid_capstyle="round", solid_joinstyle="round", zorder=6)
        # Private views must not reveal the other agent's route.
        if view == "a":
            b_line.set_visible(False)
        elif view == "b":
            a_line.set_visible(False)
        self.routes[view] = (a_line, b_line)

    def _markers(self, ax, view):
        # Markers are slightly smaller than one cell; thin white rim for quick recognition.
        a = Circle((0, 0), radius=0.30, facecolor="#C91E3A", edgecolor="white",
                   linewidth=0.65, zorder=8, visible=False)
        b = Rectangle((-0.31, -0.31), 0.62, 0.62,
                      facecolor="#006FC9", edgecolor="white", linewidth=0.65,
                      zorder=8, visible=False)
        # A/B private views show only the observing agent's own marker.
        if view == "a":
            b.set_visible(False)
        elif view == "b":
            a.set_visible(False)
        ax.add_patch(a); ax.add_patch(b)
        self.markers[view] = (a, b)

    @staticmethod
    def _set_route(line, route):
        if len(route) >= 2:
            points = np.frombuffer(route, dtype=np.int32).reshape(-1, 2)
            line.set_data(points[:, 0], points[:, 1])
        else:
            line.set_data([], [])

    @staticmethod
    def _set_marker(marker, position):
        if position is None:
            marker.set_visible(False)
        else:
            if isinstance(marker, Circle):
                marker.center = position
            else:
                # Rectangle is 0.62 x 0.62, so subtract half its size
                # to keep its geometric center exactly on the grid coordinate.
                half = marker.get_width() / 2.0
                marker.set_xy((position[0] - half, position[1] - half))
            marker.set_visible(True)

    def update(self, state: ReplayState, draw: bool = True):
        for view, image in self.images.items():
            if view == "global":
                image.set_data(state.explored_codes)
            elif view == "a":
                image.set_data(state.known_a)
            else:
                image.set_data(state.known_b)
            a_line, b_line = self.routes[view]
            self._set_route(a_line, state.route_a)
            self._set_route(b_line, state.route_b)
            # Enforce privacy on every update as well as at initialization.
            a_line.set_visible(view != "b")
            b_line.set_visible(view != "a")
            marker_a, marker_b = self.markers[view]
            self._set_marker(marker_a, state.position_a)
            self._set_marker(marker_b, state.position_b)
            marker_a.set_visible(view != "b" and state.position_a is not None)
            marker_b.set_visible(view != "a" and state.position_b is not None)
        distance = "-" if state.distance is None else str(state.distance)
        labels = {"success_adjacent":"成功相邻汇合", "success_same_cell":"成功同格汇合",
                  "running":"进行中", "timeout":"达到步数上限", "failed":"失败"}
        actions = {"up":"上", "down":"下", "left":"左", "right":"右", "wait":"等待"}
        status = labels.get(str(state.status), str(state.status))
        titles = {
            "global": f"全局地图  ·  Step {state.step}  ·  距离 {distance}  ·  {status}",
            "a": f"A 私有视角  ·  {actions.get(str(state.action_a), state.action_a)}  ·  已知 {int(np.count_nonzero(state.known_a != -1))} 格",
            "b": f"B 私有视角  ·  {actions.get(str(state.action_b), state.action_b)}  ·  已知 {int(np.count_nonzero(state.known_b != -1))} 格",
        }
        for ax, view in zip(self.axes, [self.view] if self.view != "all" else ["global", "a", "b"]):
            ax.set_title(titles[view], fontsize=8.5 if self.view == "all" else 12, fontweight="bold", pad=7)
        # Keep A/B private views fitted to the currently explored bounding boxes.
        # This is intentionally persistent: every replay frame can expand the
        # visible region without requiring the user to press the fit button.
        self.fit_agent_views(state, draw=False)
        if draw:
            self.figure.canvas.draw_idle()

    def fit_agent_views(self, state: ReplayState, draw: bool = True):
        for view, known in (("a", state.known_a), ("b", state.known_b)):
            if view not in self.images: continue
            ax = self.images[view].axes
            ys, xs = np.where(known != -1)
            if len(xs) == 0: continue
            margin_x = max(3, int((int(xs.max()) - int(xs.min()) + 1) * 0.08))
            margin_y = max(3, int((int(ys.max()) - int(ys.min()) + 1) * 0.08))
            ax.set_xlim(max(-0.5, int(xs.min())-margin_x), min(self.data.width-0.5, int(xs.max())+margin_x))
            ax.set_ylim(min(self.data.height-0.5, int(ys.max())+margin_y), max(-0.5, int(ys.min())-margin_y))
        if draw:
            self.figure.canvas.draw_idle()

    def reset_view(self):
        for ax, view, position in zip(self.axes, [self.view] if self.view != "all" else ["global", "a", "b"], self.base_positions):
            title = {"global":"全局地图", "a":"A 私有视角", "b":"B 私有视角"}[view]
            ax.set_position(position)
            self._format_axis(ax, title)
        self.figure.canvas.draw_idle()
