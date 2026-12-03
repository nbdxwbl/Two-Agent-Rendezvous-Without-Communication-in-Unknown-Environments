from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from .data import ExperimentData, ExperimentReader
from .renderer import MapRenderer
from .state import ReplayController


class TrajectoryReplayWindow:
    """A focused replay window opened directly from an analysis detail row."""

    def __init__(self, parent: tk.Misc, run_dir: str | Path, record: dict | None = None, on_close=None):
        self.parent = parent
        self.run_dir = Path(run_dir).expanduser().resolve()
        self.reader = ExperimentReader(self.run_dir)
        self.data = ExperimentData(
            self.reader.run_dir, self.reader.metadata, self.reader.summary,
            self.reader.grid, self.reader.steps_path, self.reader.map_path,
        )
        self.controller = ReplayController(self.reader)
        self.record = record or {}
        self.on_close = on_close
        self.window = tk.Toplevel(parent)
        self.window.title(f"运动轨迹回放 · {self.run_dir.name}")
        sw, sh = self.window.winfo_screenwidth(), self.window.winfo_screenheight()
        self.window.geometry(f"{min(1580, max(1120, sw - 70))}x{min(980, max(720, sh - 90))}")
        self.window.minsize(1050, 680)
        self.window.configure(bg="#f4f7fb")
        # Keep this as a normal top-level desktop window so Windows provides
        # native minimize, maximize/restore and close controls in the title bar.
        self.window.resizable(True, True)
        self._is_window_fullscreen = False
        self._is_window_zoomed_fallback = False
        self._windowed_geometry = self.window.geometry()

        self.canvas = None
        self.toolbar = None
        self.renderer = None
        self.fullscreen_views: list[dict] = []
        self.playing = False
        self.after_id = None
        self.slider_guard = False
        self.speed_var = tk.StringVar(value="1x")
        self.step_var = tk.IntVar(value=0)
        self.step_text_var = tk.StringVar(value="正在准备轨迹…")
        self.info_vars = {key: tk.StringVar(value="—") for key in ("map", "algorithms", "starts", "parameters", "result")}

        self._build_ui()
        self._update_info()
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<space>", lambda _e: self.toggle_play())
        self.window.bind("<Left>", lambda _e: self.step_by(-1))
        self.window.bind("<Right>", lambda _e: self.step_by(1))
        self.window.bind("<Escape>", lambda _e: self.exit_window_fullscreen(), add="+")
        self.seek(0)

    def _build_ui(self):
        header = ttk.Frame(self.window, padding=(16, 10, 16, 8))
        header.pack(fill="x")
        ttk.Label(header, text="双智能体运动轨迹", font=("Microsoft YaHei UI", 16, "bold"), foreground="#17324d").pack(side="left")
        header_actions = ttk.Frame(header)
        header_actions.pack(side="right")
        ttk.Label(header_actions, text=f"Run：{self.run_dir.name}", style="Sub.TLabel").pack(side="right", padx=(8, 10))
        self.window_fullscreen_button = ttk.Button(
            header_actions, text="⛶ 全屏", command=self.toggle_window_fullscreen
        )
        self.window_fullscreen_button.pack(side="right")

        info = ttk.LabelFrame(self.window, text="实验信息", padding=(10, 7))
        info.pack(fill="x", padx=12, pady=(0, 6))
        labels = (("map", "地图"), ("algorithms", "算法组合"), ("starts", "初始条件"), ("parameters", "关键参数"), ("result", "实验结果"))
        for i, (key, label) in enumerate(labels):
            cell = ttk.Frame(info, padding=(5, 3))
            cell.grid(row=i // 2, column=i % 2, sticky="ew", padx=4, pady=2)
            ttk.Label(cell, text=label, font=("Microsoft YaHei UI", 8, "bold"), foreground="#526174").pack(anchor="w")
            ttk.Label(cell, textvariable=self.info_vars[key], wraplength=680, justify="left").pack(anchor="w", fill="x", pady=(2, 0))
        info.columnconfigure(0, weight=1)
        info.columnconfigure(1, weight=1)

        map_host = ttk.LabelFrame(self.window, text="地图与双方私有视角", padding=(8, 6))
        map_host.pack(fill="both", expand=True, padx=12, pady=5)
        tools = ttk.Frame(map_host)
        tools.pack(fill="x", pady=(0, 4))
        ttk.Label(tools, text="地图查看：", font=("Microsoft YaHei UI", 9, "bold")).pack(side="left", padx=(2, 6))
        ttk.Button(tools, text="三视角全屏 ⛶", command=lambda: self.open_fullscreen("all")).pack(side="left", padx=3)
        ttk.Button(tools, text="全局地图", command=lambda: self.open_fullscreen("global")).pack(side="left", padx=3)
        ttk.Button(tools, text="A 视角", command=lambda: self.open_fullscreen("a")).pack(side="left", padx=3)
        ttk.Button(tools, text="B 视角", command=lambda: self.open_fullscreen("b")).pack(side="left", padx=3)
        ttk.Button(tools, text="适配 A/B 探索区", command=self.fit_agent_views).pack(side="right", padx=3)
        ttk.Button(tools, text="恢复全图", command=self.reset_view).pack(side="right", padx=3)
        ttk.Button(tools, text="颜色说明", command=self.show_color_guide).pack(side="right", padx=3)
        self.figure = Figure(figsize=(15, 6.2), dpi=155, facecolor="white")
        self.renderer = MapRenderer(self.figure, self.data)
        self.canvas = FigureCanvasTkAgg(self.figure, master=map_host)
        self.canvas.draw()
        self.canvas.mpl_connect("button_press_event", self._on_map_double_click)
        self._bind_ctrl_wheel()

        # Reserve the bottom rows BEFORE packing the expanding map canvas.
        # Tk's packer allocates space in packing order; packing the canvas first
        # with expand=True can consume the cavity and push transport controls
        # below the visible window on common Windows display configurations.
        nav_host = ttk.Frame(map_host)
        nav_host.pack(side="bottom", fill="x", pady=(2, 0))
        self.toolbar = NavigationToolbar2Tk(self.canvas, nav_host, pack_toolbar=False)
        self.toolbar.update()
        self.toolbar.pack(side="left")

        controls = ttk.LabelFrame(map_host, text="轨迹播放控制", padding=(8, 5))
        controls.pack(side="bottom", fill="x", pady=(3, 2))
        row = ttk.Frame(controls)
        row.pack(fill="x")
        ttk.Button(row, text="|◀ 起点", width=7, command=lambda: self.seek(0)).pack(side="left", padx=(0, 3))
        ttk.Button(row, text="◀ 单步", width=7, command=lambda: self.step_by(-1)).pack(side="left", padx=2)
        self.play_button = ttk.Button(row, text="▶ 播放", style="Accent.TButton", command=self.toggle_play)
        self.play_button.pack(side="left", padx=4)
        ttk.Button(row, text="单步 ▶", width=7, command=lambda: self.step_by(1)).pack(side="left", padx=2)
        ttk.Button(row, text="终点 ▶|", width=8, command=self.seek_end).pack(side="left", padx=(2, 8))
        ttk.Label(row, text="播放进度").pack(side="left", padx=(2, 5))
        self.slider = tk.Scale(
            row, from_=0, to=max(0, self.reader.total_records - 1), orient="horizontal",
            resolution=1, showvalue=False, variable=self.step_var, command=self._on_slider,
            highlightthickness=0, bd=0, bg="#f4f7fb", troughcolor="#cbd5e1",
            activebackground="#3b82f6", sliderlength=24, takefocus=True,
        )
        self.slider.pack(side="left", fill="x", expand=True, padx=(3, 10), ipady=1)
        ttk.Label(row, text="倍速").pack(side="left", padx=(2, 5))
        self.speed_box = ttk.Combobox(
            row, textvariable=self.speed_var, values=("0.25x", "0.5x", "1x", "2x", "5x", "10x"),
            width=7, state="readonly",
        )
        self.speed_box.pack(side="left", padx=(0, 4))
        foot = ttk.Frame(controls)
        foot.pack(fill="x", pady=(2, 0))
        ttk.Label(foot, textvariable=self.step_text_var, style="Sub.TLabel").pack(side="left", fill="x", expand=True)
        ttk.Label(foot, text=f"共 {self.reader.total_records:,} 条状态记录  ·  空格播放/暂停  ·  ←/→ 单步", style="Sub.TLabel").pack(side="right")

        # Pack the expanding canvas LAST so it only receives the space left
        # after the playback dock and navigation toolbar have been reserved.
        self.canvas.get_tk_widget().pack(side="top", fill="both", expand=True)

    def toggle_window_fullscreen(self):
        if self._is_window_fullscreen or self._is_window_zoomed_fallback:
            self.exit_window_fullscreen()
            return
        self._windowed_geometry = self.window.geometry()
        try:
            self.window.attributes("-fullscreen", True)
            self._is_window_fullscreen = True
            self.window_fullscreen_button.configure(text="退出全屏")
        except tk.TclError:
            try:
                self.window.state("zoomed")
                self._is_window_zoomed_fallback = True
                self.window_fullscreen_button.configure(text="还原窗口")
            except tk.TclError:
                pass

    def exit_window_fullscreen(self):
        if not (self._is_window_fullscreen or self._is_window_zoomed_fallback):
            return "break"
        try:
            if self._is_window_fullscreen:
                self.window.attributes("-fullscreen", False)
            if self._is_window_zoomed_fallback:
                self.window.state("normal")
            if self._windowed_geometry:
                self.window.geometry(self._windowed_geometry)
        except tk.TclError:
            pass
        self._is_window_fullscreen = False
        self._is_window_zoomed_fallback = False
        try:
            self.window_fullscreen_button.configure(text="⛶ 全屏")
        except tk.TclError:
            pass
        return "break"

    def show_color_guide(self):
        messagebox.showinfo(
            "地图颜色说明",
            "红色：A 智能体路线与当前位置\n"
            "蓝色：B 智能体路线与当前位置\n"
            "粉色：A 已探索区域\n"
            "浅蓝色：B 已探索区域\n"
            "紫色：双方共同探索区域\n"
            "深灰色：障碍区域\n"
            "浅灰色：未知区域\n"
            "橙色：已观测边界",
            parent=self.window,
        )

    @staticmethod
    def _algorithm_text(name, config):
        names = {
            "dfs": "DFS", "bfs": "BFS", "random_walk": "随机游走",
            "god_bfs": "GOD BFS", "god_bfs_oracle": "GOD BFS",
            "scripted_demo": "脚本策略", "static": "静止策略", "wait": "等待策略",
        }
        config = config if isinstance(config, dict) else {}
        label = names.get(str(name or "").lower(), str(name or "未知"))
        bits = []
        hand = config.get("handedness")
        if hand in ("left", "right"):
            bits.append("左优先" if hand == "left" else "右优先")
        heading = config.get("initial_heading")
        if heading:
            bits.append(f"初始朝向 {heading}")
        action = config.get("action")
        if action:
            bits.append(f"动作 {action}")
        return label + ("（" + "；".join(bits) + "）" if bits else "")

    def _update_info(self):
        meta = self.data.metadata
        summary = self.data.summary
        scenario = meta.get("scenario") if isinstance(meta.get("scenario"), dict) else {}
        cfg_a = meta.get("algorithm_a_config") if isinstance(meta.get("algorithm_a_config"), dict) else {}
        cfg_b = meta.get("algorithm_b_config") if isinstance(meta.get("algorithm_b_config"), dict) else {}
        width, height = self.data.width, self.data.height
        free = summary.get("map_free_cells", meta.get("map_free_cells", int((self.data.grid == 0).sum())))
        obstacles = summary.get("map_obstacle_cells", int((self.data.grid != 0).sum()))
        starts_a = meta.get("agent_a_start", scenario.get("agent_a_start", "—"))
        starts_b = meta.get("agent_b_start", scenario.get("agent_b_start", "—"))
        steps = summary.get("steps", meta.get("steps", self.reader.total_records - 1))
        max_steps = summary.get("max_steps", meta.get("max_steps", scenario.get("max_steps", "—")))
        n = meta.get("common_component_size_n", scenario.get("common_component_size_n", "—"))
        try:
            n_value = float(n)
            two_n = int(2 * n_value) if n_value > 0 else "—"
        except (TypeError, ValueError):
            two_n = "—"
        status = summary.get("status", meta.get("status", "未知"))
        elapsed = summary.get("elapsed_seconds", meta.get("elapsed_seconds"))
        assumptions = meta.get("model_assumptions") if isinstance(meta.get("model_assumptions"), dict) else {}
        communication = "无通信" if assumptions.get("communication") is False else ("通信允许" if assumptions.get("communication") is True else "通信规则未记录")
        seed_a = meta.get("agent_a_algorithm_seed", meta.get("algorithm_seed", "—"))
        seed_b = meta.get("agent_b_algorithm_seed", meta.get("algorithm_seed", "—"))
        start_seed = scenario.get("start_seed", meta.get("start_seed", "—"))
        self.info_vars["map"].set(f"{meta.get('map_id', meta.get('map_name', '未知地图'))}  ·  {width}×{height}  ·  可通行 {free} 格  ·  障碍 {obstacles} 格")
        self.info_vars["algorithms"].set(
            f"A：{self._algorithm_text(meta.get('algorithm_a'), cfg_a)}    |    "
            f"B：{self._algorithm_text(meta.get('algorithm_b'), cfg_b)}"
        )
        self.info_vars["starts"].set(
            f"A 起点 {starts_a}（{cfg_a.get('initial_heading', '朝向未知')}）    |    "
            f"B 起点 {starts_b}（{cfg_b.get('initial_heading', '朝向未知')}）    |    "
            f"初始距离 {summary.get('initial_distance', meta.get('initial_distance', '—'))}"
        )
        self.info_vars["parameters"].set(
            f"N={n}  |  2N={two_n}  |  步数上限={max_steps}  |  "
            f"算法种子 A:{seed_a}/B:{seed_b}  |  起点种子={start_seed}  |  {communication}"
        )
        self.info_vars["result"].set(
            f"{self._status_text(status)}    |    实际步数 {steps}    |    "
            f"最终距离 {summary.get('final_distance', meta.get('final_distance', '—'))}    |    "
            f"耗时 {elapsed if elapsed is not None else '未记录'} 秒"
        )

    @staticmethod
    def _status_text(status):
        return {
            "success_adjacent": "成功汇合（相邻）", "success_same_cell": "成功汇合（同格）",
            "running": "运行中", "timeout": "达到步数上限", "failed": "失败",
        }.get(str(status), str(status or "未知"))

    def _step_description(self, state):
        total = max(0, self.reader.total_records - 1)
        return (
            f"第 {state.step:,} / {total:,} 步  |  双方距离 {state.distance if state.distance is not None else '—'}  |  "
            f"A：{state.action_a} / {state.outcome_a}  |  B：{state.action_b} / {state.outcome_b}  |  "
            f"{self._status_text(state.status)}"
        )

    def _bind_ctrl_wheel(self):
        widget = self.canvas.get_tk_widget()
        widget.bind("<Control-MouseWheel>", self._on_ctrl_wheel, add="+")
        widget.bind("<Control-Button-4>", lambda e: self._zoom_at_pointer(e, .82), add="+")
        widget.bind("<Control-Button-5>", lambda e: self._zoom_at_pointer(e, 1.22), add="+")

    def _on_ctrl_wheel(self, event):
        return self._zoom_at_pointer(event, .82 if event.delta > 0 else 1.22)

    def _zoom_at_pointer(self, event, factor):
        if self.canvas is None or self.renderer is None:
            return "break"
        widget = self.canvas.get_tk_widget()
        ww, wh = max(1, widget.winfo_width()), max(1, widget.winfo_height())
        cw, ch = self.canvas.get_width_height()
        px, py = event.x * cw / ww, (wh - event.y) * ch / wh
        for ax in self.renderer.axes:
            if ax.bbox.contains(px, py):
                xc, yc = ax.transData.inverted().transform((px, py))
                x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
                ax.set_xlim(xc + (x0 - xc) * factor, xc + (x1 - xc) * factor)
                ax.set_ylim(yc + (y0 - yc) * factor, yc + (y1 - yc) * factor)
                self.canvas.draw_idle()
                break
        return "break"

    def _on_map_double_click(self, event):
        if not getattr(event, "dblclick", False) or event.inaxes is None:
            return
        views = ["global", "a", "b"] if len(self.renderer.axes) == 3 else [self.renderer.view]
        try:
            self.open_fullscreen(views[self.renderer.axes.index(event.inaxes)])
        except (ValueError, IndexError):
            return

    def open_fullscreen(self, view="all"):
        titles = {"all": "三视角地图全屏", "global": "全局地图全屏", "a": "A 私有视角全屏", "b": "B 私有视角全屏"}
        win = tk.Toplevel(self.window)
        win.title(titles.get(view, "地图全屏"))
        win.configure(bg="white")
        try:
            win.attributes("-fullscreen", True)
        except tk.TclError:
            try:
                win.state("zoomed")
            except tk.TclError:
                win.geometry("1500x900")
        top = ttk.Frame(win, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text=titles.get(view, "地图全屏"), font=("Microsoft YaHei UI", 12, "bold")).pack(side="left")
        ttk.Label(top, text="A：红色圆点 / 红色路线    B：蓝色方点 / 蓝色路线    ←/→ 单步  ·  空格播放/暂停", style="Sub.TLabel").pack(side="left", padx=16)
        host = ttk.Frame(win)
        host.pack(fill="both", expand=True)
        fig = Figure(figsize=(17, 9) if view == "all" else (13, 10), dpi=150, facecolor="white")
        renderer = MapRenderer(fig, self.data, view=view)
        renderer.update(self.controller.state)
        canvas = FigureCanvasTkAgg(fig, master=host)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        widget = canvas.get_tk_widget()
        widget.bind("<Control-MouseWheel>", lambda e: self._zoom_fullscreen(e, canvas, renderer, .82 if e.delta > 0 else 1.22), add="+")
        widget.bind("<Control-Button-4>", lambda e: self._zoom_fullscreen(e, canvas, renderer, .82), add="+")
        widget.bind("<Control-Button-5>", lambda e: self._zoom_fullscreen(e, canvas, renderer, 1.22), add="+")
        record = {"window": win, "renderer": renderer, "canvas": canvas}
        self.fullscreen_views.append(record)

        def cleanup():
            if record in self.fullscreen_views:
                self.fullscreen_views.remove(record)
            try:
                win.destroy()
            except tk.TclError:
                pass

        ttk.Button(top, text="颜色说明", command=lambda: self.show_color_guide()).pack(side="right", padx=5)
        ttk.Button(top, text="退出全屏（Esc）", command=cleanup).pack(side="right")
        # Bind shortcuts to both the Toplevel and its canvas: the canvas owns
        # keyboard focus while the fullscreen replay window is active.
        win.bind("<Left>", lambda _e: self._fullscreen_step(-1), add="+")
        win.bind("<Right>", lambda _e: self._fullscreen_step(1), add="+")
        win.bind("<space>", lambda _e: self._fullscreen_toggle_play(), add="+")
        widget.bind("<Left>", lambda _e: self._fullscreen_step(-1), add="+")
        widget.bind("<Right>", lambda _e: self._fullscreen_step(1), add="+")
        widget.bind("<space>", lambda _e: self._fullscreen_toggle_play(), add="+")
        win.bind("<Escape>", lambda _e: cleanup(), add="+")
        win.protocol("WM_DELETE_WINDOW", cleanup)
        try:
            win.focus_force()
            widget.focus_set()
        except tk.TclError:
            pass
        win.after(120, lambda: widget.focus_set() if win.winfo_exists() else None)

    def _fullscreen_step(self, amount):
        self.step_by(amount)
        return "break"

    def _fullscreen_toggle_play(self):
        self.toggle_play()
        return "break"

    @staticmethod
    def _zoom_fullscreen(event, canvas, renderer, factor):
        widget = canvas.get_tk_widget()
        ww, wh = max(1, widget.winfo_width()), max(1, widget.winfo_height())
        cw, ch = canvas.get_width_height()
        px, py = event.x * cw / ww, (wh - event.y) * ch / wh
        for ax in renderer.axes:
            if ax.bbox.contains(px, py):
                xc, yc = ax.transData.inverted().transform((px, py))
                x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
                ax.set_xlim(xc + (x0 - xc) * factor, xc + (x1 - xc) * factor)
                ax.set_ylim(yc + (y0 - yc) * factor, yc + (y1 - yc) * factor)
        canvas.draw_idle()
        return "break"

    def _update_fullscreen_views(self, state):
        alive = []
        for item in self.fullscreen_views:
            try:
                if item["window"].winfo_exists():
                    item["renderer"].update(state)
                    alive.append(item)
            except tk.TclError:
                pass
        self.fullscreen_views = alive

    def fit_agent_views(self):
        self.renderer.fit_agent_views(self.controller.state)

    def reset_view(self):
        self.renderer.reset_view()

    def _on_slider(self, value):
        if not self.slider_guard and self.controller is not None:
            try:
                self.seek(int(float(value)))
            except Exception as exc:
                self.step_text_var.set(f"跳转失败：{exc}")

    def seek(self, index):
        if self.controller is None:
            return
        self.pause()
        state = self.controller.seek(index)
        self.renderer.update(state)
        self._update_fullscreen_views(state)
        self.slider_guard = True
        self.step_var.set(self.controller.current_index)
        self.slider_guard = False
        self.step_text_var.set(self._step_description(state))

    def step_by(self, amount):
        if self.controller is not None:
            self.seek(self.controller.current_index + amount)

    def seek_end(self):
        self.seek(self.reader.total_records - 1)

    def toggle_play(self):
        if self.controller is None:
            return
        if self.playing:
            self.pause()
            return
        if self.controller.current_index >= self.reader.total_records - 1:
            self.seek(0)
        self.playing = True
        self.play_button.configure(text="Ⅱ 暂停")
        self._play_tick()

    def _play_tick(self):
        if not self.playing or self.controller is None:
            return
        index = self.controller.current_index + 1
        if index >= self.reader.total_records:
            self.pause()
            return
        try:
            state = self.controller.seek(index)
            self.renderer.update(state)
            self._update_fullscreen_views(state)
            self.slider_guard = True
            self.step_var.set(self.controller.current_index)
            self.slider_guard = False
            self.step_text_var.set(self._step_description(state))
            speed = float(self.speed_var.get().lower().replace("x", ""))
            self.after_id = self.window.after(max(1, int(160 / speed)), self._play_tick)
        except Exception as exc:
            self.pause()
            messagebox.showerror("回放错误", str(exc), parent=self.window)

    def pause(self):
        self.playing = False
        if self.after_id is not None:
            try:
                self.window.after_cancel(self.after_id)
            except tk.TclError:
                pass
            self.after_id = None
        if hasattr(self, "play_button"):
            self.play_button.configure(text="▶ 播放")

    def close(self):
        self.pause()
        for item in list(self.fullscreen_views):
            try:
                item["window"].destroy()
            except tk.TclError:
                pass
        self.fullscreen_views.clear()
        self.reader.close()
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        if callable(self.on_close):
            self.on_close()
            self.on_close = None


class ExperimentComparisonReplayWindow:
    """Synchronized global-map replay for exactly two experiment runs."""

    def __init__(self, parent: tk.Misc, run_dirs, records=None, on_close=None):
        if len(run_dirs) != 2:
            raise ValueError("Synchronized map comparison requires exactly two experiment runs.")
        self.parent = parent
        self.run_dirs = [Path(path).expanduser().resolve() for path in run_dirs]
        self.records = list(records or [{}, {}])
        self.on_close = on_close
        self.readers = []
        self.data = []
        self.controllers = []
        self.renderers = []
        self.canvases = []
        self.success_indices = []
        self.status_vars = []
        self.status_labels = []
        self.playing = False
        self.after_id = None
        self.slider_guard = False
        self.current_round = 0
        self.speed_var = tk.StringVar(value="1x")
        self.step_var = tk.IntVar(value=0)
        self.step_text_var = tk.StringVar(value="正在准备同步回放…")

        try:
            for run_dir in self.run_dirs:
                reader = ExperimentReader(run_dir)
                self.readers.append(reader)
                self.data.append(ExperimentData(
                    reader.run_dir, reader.metadata, reader.summary,
                    reader.grid, reader.steps_path, reader.map_path,
                ))
                self.controllers.append(ReplayController(reader))
                self.success_indices.append(self._success_freeze_index(reader))
        except Exception:
            for reader in self.readers:
                reader.close()
            raise

        self.max_round = max(max(0, reader.total_records - 1) for reader in self.readers)
        self.window = tk.Toplevel(parent)
        self.window.title("双实验全局地图同步对比")
        sw, sh = self.window.winfo_screenwidth(), self.window.winfo_screenheight()
        self.window.geometry(f"{min(1780, max(1180, sw - 50))}x{min(980, max(700, sh - 80))}")
        self.window.minsize(1100, 680)
        self.window.configure(bg="#f4f7fb")
        self._build_ui()
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<space>", lambda _e: self.toggle_play())
        self.window.bind("<Left>", lambda _e: self.step_by(-1))
        self.window.bind("<Right>", lambda _e: self.step_by(1))
        self.seek(0)

    @staticmethod
    def _success_freeze_index(reader: ExperimentReader) -> int | None:
        """Return the terminal frame for a successful run, otherwise None.

        Experiment runs are recorded through their terminal outcome. The last
        JSONL state is therefore the exact successful meeting frame when the
        run summary or final step marks the run successful.
        """
        last_index = max(0, reader.total_records - 1)
        summary = reader.summary if isinstance(reader.summary, dict) else {}
        metadata = reader.metadata if isinstance(reader.metadata, dict) else {}
        status = str(summary.get("status", metadata.get("status", ""))).lower()
        success_value = summary.get("success", metadata.get("success"))
        success = success_value is True or str(success_value).strip().lower() in {"1", "true", "yes"}
        success = success or status.startswith("success")
        try:
            final_status = str(reader.read_step(last_index).get("status", "")).lower()
            success = success or final_status.startswith("success")
        except Exception:
            pass
        return last_index if success else None

    def _experiment_description(self, index: int, data: ExperimentData, run_dir: Path) -> str:
        metadata = data.metadata
        summary = data.summary
        record = self.records[index] if index < len(self.records) and isinstance(self.records[index], dict) else {}
        scenario = metadata.get("scenario") if isinstance(metadata.get("scenario"), dict) else {}
        map_name = record.get("map_name") or metadata.get("map_name", metadata.get("map_id", run_dir.name))
        algorithm_pair = record.get("algorithm_pair_label") or (
            f"{metadata.get('algorithm_a', '未知算法')} vs {metadata.get('algorithm_b', '未知算法')}"
        )
        width, height = data.width, data.height
        steps = summary.get("steps", metadata.get("steps", max(0, self.readers[index].total_records - 1)))
        start_seed = record.get("start_seed", scenario.get("start_seed", metadata.get("start_seed", "—")))
        start_a = metadata.get("agent_a_start", scenario.get("agent_a_start", "—"))
        start_b = metadata.get("agent_b_start", scenario.get("agent_b_start", "—"))
        return (
            f"{map_name} ({width}×{height})  |  {algorithm_pair}\n"
            f"A 起点 {start_a}  ·  B 起点 {start_b}  ·  起点种子 {start_seed}  ·  实际步数 {steps}"
        )

    def _build_ui(self):
        header = ttk.Frame(self.window, padding=(14, 10, 14, 7))
        header.pack(fill="x")
        ttk.Label(
            header, text="双实验全局地图同步对比",
            font=("Microsoft YaHei UI", 16, "bold"), foreground="#17324d",
        ).pack(side="left")
        ttk.Label(
            header, text="共享同一回合进度；成功汇合的实验停留在成功帧",
            style="Sub.TLabel",
        ).pack(side="left", padx=16, pady=(4, 0))

        controls = ttk.LabelFrame(self.window, text="同步回放控制", padding=(9, 5))
        controls.pack(fill="x", padx=12, pady=(3, 9))
        row = ttk.Frame(controls)
        row.pack(fill="x")
        ttk.Button(row, text="|◀ 起点", width=7, command=lambda: self.seek(0)).pack(side="left", padx=(0, 3))
        ttk.Button(row, text="◀ 单步", width=7, command=lambda: self.step_by(-1)).pack(side="left", padx=2)
        self.play_button = ttk.Button(
            row, text="▶ 播放", style="Accent.TButton", command=self.toggle_play,
        )
        self.play_button.pack(side="left", padx=4)
        ttk.Button(row, text="单步 ▶", width=7, command=lambda: self.step_by(1)).pack(side="left", padx=2)
        ttk.Button(row, text="终点 ▶|", width=8, command=self.seek_end).pack(side="left", padx=(2, 8))
        ttk.Label(row, text="同步回合").pack(side="left", padx=(2, 5))
        self.slider = tk.Scale(
            row, from_=0, to=self.max_round, orient="horizontal", resolution=1,
            showvalue=False, variable=self.step_var, command=self._on_slider,
            highlightthickness=0, bd=0, bg="#f4f7fb", troughcolor="#cbd5e1",
            activebackground="#3b82f6", sliderlength=24, takefocus=True,
        )
        self.slider.pack(side="left", fill="x", expand=True, padx=(3, 10), ipady=1)
        ttk.Label(row, text="倍速").pack(side="left", padx=(2, 5))
        self.speed_box = ttk.Combobox(
            row, textvariable=self.speed_var,
            values=("0.25x", "0.5x", "1x", "2x", "5x", "10x"),
            width=7, state="readonly",
        )
        self.speed_box.pack(side="left", padx=(0, 4))
        foot = ttk.Frame(controls)
        foot.pack(fill="x", pady=(2, 0))
        ttk.Label(foot, textvariable=self.step_text_var, style="Sub.TLabel").pack(side="left", fill="x", expand=True)
        ttk.Label(
            foot, text="空格播放/暂停  ·  ←/→ 单步  ·  成功实验自动冻结",
            style="Sub.TLabel",
        ).pack(side="right")

        map_host = ttk.Frame(self.window, padding=(8, 2, 8, 0))
        map_host.pack(fill="both", expand=True)
        map_host.grid_columnconfigure(0, weight=1, uniform="comparison_maps")
        map_host.grid_columnconfigure(1, weight=1, uniform="comparison_maps")
        map_host.grid_rowconfigure(0, weight=1)

        for index, (data, run_dir) in enumerate(zip(self.data, self.run_dirs)):
            pane_label = "实验 A" if index == 0 else "实验 B"
            pane = ttk.LabelFrame(map_host, text=pane_label, padding=(7, 5))
            pane.grid(row=0, column=index, sticky="nsew", padx=5, pady=4)
            pane.grid_columnconfigure(0, weight=1)
            pane.grid_rowconfigure(2, weight=1)
            ttk.Label(
                pane, text=self._experiment_description(index, data, run_dir),
                wraplength=700, justify="left", style="Sub.TLabel",
            ).grid(row=0, column=0, sticky="ew", padx=3, pady=(0, 3))
            status_var = tk.StringVar(value="回放中")
            status_label = ttk.Label(
                pane, textvariable=status_var,
                font=("Microsoft YaHei UI", 10, "bold"), foreground="#64748b",
            )
            status_label.grid(row=1, column=0, sticky="w", padx=3, pady=(0, 3))
            self.status_vars.append(status_var)
            self.status_labels.append(status_label)

            figure = Figure(figsize=(7.4, 5.8), dpi=145, facecolor="white")
            renderer = MapRenderer(figure, data, view="global")
            canvas = FigureCanvasTkAgg(figure, master=pane)
            canvas.draw()
            canvas.get_tk_widget().grid(row=2, column=0, sticky="nsew")
            self.renderers.append(renderer)
            self.canvases.append(canvas)



    @staticmethod
    def _synchronized_target_index(round_index: int, total_records: int, success_index: int | None = None) -> int:
        last_index = max(0, int(total_records) - 1)
        target = min(max(0, int(round_index)), last_index)
        if success_index is not None:
            target = min(target, max(0, int(success_index)))
        return target

    def _target_index(self, run_index: int, round_index: int) -> int:
        return self._synchronized_target_index(
            round_index,
            self.readers[run_index].total_records,
            self.success_indices[run_index],
        )

    def _render_round(self, round_index: int):
        self.current_round = max(0, min(int(round_index), self.max_round))
        current_steps = []
        for index, (controller, renderer, reader) in enumerate(zip(self.controllers, self.renderers, self.readers)):
            target = self._target_index(index, self.current_round)
            state = controller.seek(target)
            renderer.update(state)
            current_step = state.step if state.step >= 0 else target
            current_steps.append(current_step)
            success_index = self.success_indices[index]
            if success_index is not None and self.current_round >= success_index:
                label = f"✓ 成功汇合 · 第 {current_step:,} 轮"
                color = "#15803d"
            elif target >= reader.total_records - 1 and str(state.status).lower() in {"timeout", "failed"}:
                label = "未成功汇合"
                color = "#b42318"
            else:
                label = "回放中"
                color = "#64748b"
            self.status_vars[index].set(label)
            self.status_labels[index].configure(foreground=color)

        self.slider_guard = True
        self.step_var.set(self.current_round)
        self.slider_guard = False
        self.step_text_var.set(
            f"同步回合 {self.current_round:,}/{self.max_round:,}  |  "
            f"实验 A 当前第 {current_steps[0]:,} 轮  ·  "
            f"实验 B 当前第 {current_steps[1]:,} 轮"
        )

    def _on_slider(self, value):
        if self.slider_guard:
            return
        try:
            self.pause()
            self._render_round(int(float(value)))
        except Exception as exc:
            self.step_text_var.set(f"跳转失败：{exc}")

    def seek(self, index: int):
        self.pause()
        try:
            self._render_round(index)
        except Exception as exc:
            messagebox.showerror("同步回放错误", str(exc), parent=self.window)

    def step_by(self, amount: int):
        self.seek(self.current_round + amount)

    def seek_end(self):
        self.seek(self.max_round)

    def toggle_play(self):
        if self.playing:
            self.pause()
            return
        if self.current_round >= self.max_round:
            self._render_round(0)
        self.playing = True
        self.play_button.configure(text="Ⅱ 暂停")
        self._play_tick()

    def _play_tick(self):
        if not self.playing:
            return
        next_round = self.current_round + 1
        if next_round > self.max_round:
            self.pause()
            return
        try:
            self._render_round(next_round)
            if self.current_round >= self.max_round:
                self.pause()
                return
            speed = float(self.speed_var.get().lower().replace("x", ""))
            self.after_id = self.window.after(max(1, int(160 / speed)), self._play_tick)
        except Exception as exc:
            self.pause()
            messagebox.showerror("同步回放错误", str(exc), parent=self.window)

    def pause(self):
        self.playing = False
        if self.after_id is not None:
            try:
                self.window.after_cancel(self.after_id)
            except tk.TclError:
                pass
            self.after_id = None
        if hasattr(self, "play_button"):
            self.play_button.configure(text="▶ 播放")

    def close(self):
        self.pause()
        for reader in self.readers:
            reader.close()
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        if callable(self.on_close):
            self.on_close()
            self.on_close = None
