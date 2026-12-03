from __future__ import annotations

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import tempfile
import zipfile
import os
import sys
import shutil
from typing import Any

import matplotlib
import numpy as np
from matplotlib import font_manager
_available_fonts = {font.name for font in font_manager.fontManager.ttflist}
_preferred_fonts = ["Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Noto Sans CJK JP", "AR PL SungtiL GB"]
_cjk_font = next((name for name in _preferred_fonts if name in _available_fonts), "DejaVu Sans")
matplotlib.rcParams["font.sans-serif"] = [_cjk_font, "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from core.analysis_engine import deduplicate_records, group_summary, map_summary, summarize
from core.exporters import DETAIL_FIELDS, export_csv, export_excel
from core.importers import looks_like_batch_csv, read_batch_csv, read_experiment_folder
from core.god_baselines import (
    attach_god_metrics, deduplicate_baselines, load_baseline_csv,
    read_god_baselines_from_csv, read_god_baselines_from_folder, save_baseline_csv,
)
from core.table_sorting import sort_rows
from dual_agent_viewer.data import find_experiment_folders
from dual_agent_viewer.replay_window import TrajectoryReplayWindow, ExperimentComparisonReplayWindow

if getattr(sys, "frozen", False):
    APP_ROOT = Path(sys.executable).resolve().parent
    RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", APP_ROOT))
    _local_data_root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    DEFAULT_BASELINE_PATH = _local_data_root / "DualAgentExperimentWorkbench" / "data" / "god_baseline_index.csv"
    DEFAULT_BASELINE_SEED = RESOURCE_ROOT / "data" / "god_baseline_index.csv"
else:
    APP_ROOT = Path(__file__).resolve().parents[1]
    DEFAULT_BASELINE_PATH = APP_ROOT / "data" / "god_baseline_index.csv"
    DEFAULT_BASELINE_SEED = DEFAULT_BASELINE_PATH


class ScrollableFrame(ttk.Frame):
    """Vertical scroll container for notebook pages."""
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background="#f4f7fb")
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, padding=14, style="Page.TFrame")
        self.window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>", self._sync_region)
        self.canvas.bind("<Configure>", self._sync_width)
        self.canvas.bind_all("<MouseWheel>", self._mousewheel, add="+")

    def _sync_region(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _sync_width(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)

    def _mousewheel(self, event):
        widget = self.winfo_containing(event.x_root, event.y_root)
        if widget is None or widget.winfo_toplevel() is not self.winfo_toplevel():
            return
        inner_path = str(self.inner)
        widget_path = str(widget)
        if widget_path != inner_path and not widget_path.startswith(inner_path + "."):
            return
        self.canvas.yview_scroll(int(-event.delta / 120), "units")


class AnalyzerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("双智能体实验工作台 | DualAgent Experiment Workbench")
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        self.geometry(f"{min(1500, max(1120, screen_width - 80))}x{min(980, max(760, screen_height - 100))}")
        self.minsize(1120, 760)
        self.records: list[dict[str, Any]] = []
        self.filtered: list[dict[str, Any]] = []
        self.warnings: list[str] = []
        self.sources: list[str] = []
        self.baselines: list[dict[str, Any]] = []
        self.baseline_warnings: list[str] = []
        self.baseline_sources: list[str] = []
        self._detail_tables: dict[str, dict[str, Any]] = {}
        self._replay_windows = []
        self._import_temp_dirs: list[tempfile.TemporaryDirectory] = []
        self._build_style()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.close)
        if not DEFAULT_BASELINE_PATH.is_file() and DEFAULT_BASELINE_SEED.is_file():
            try:
                DEFAULT_BASELINE_PATH.parent.mkdir(parents=True, exist_ok=True)
                if DEFAULT_BASELINE_SEED.resolve() != DEFAULT_BASELINE_PATH.resolve():
                    shutil.copy2(DEFAULT_BASELINE_SEED, DEFAULT_BASELINE_PATH)
            except OSError:
                pass
        if DEFAULT_BASELINE_PATH.is_file():
            self.baselines, warnings = load_baseline_csv(DEFAULT_BASELINE_PATH)
            self.baseline_warnings.extend(warnings)
        self._refresh_all()

    def _build_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        self.configure(background="#f4f7fb")
        style.configure("TFrame", background="#f4f7fb")
        style.configure("Page.TFrame", background="#f4f7fb")
        style.configure("TLabel", background="#f4f7fb", foreground="#243b53", font=("Microsoft YaHei UI", 9))
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 19, "bold"), foreground="#18324b")
        style.configure("Sub.TLabel", font=("Microsoft YaHei UI", 9), foreground="#64748b")
        style.configure("Header.TFrame", background="#17324d")
        style.configure("HeaderTitle.TLabel", background="#17324d", foreground="#ffffff", font=("Microsoft YaHei UI", 19, "bold"))
        style.configure("HeaderSub.TLabel", background="#17324d", foreground="#c7d6e5", font=("Microsoft YaHei UI", 9))
        style.configure("KPIValue.TLabel", background="#ffffff", font=("Microsoft YaHei UI", 20, "bold"), foreground="#173f63")
        style.configure("KPIName.TLabel", background="#ffffff", font=("Microsoft YaHei UI", 9), foreground="#64748b")
        style.configure("Treeview", rowheight=30, font=("Microsoft YaHei UI", 9), background="#ffffff", fieldbackground="#ffffff", foreground="#243b53", bordercolor="#dbe5ef")
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 9, "bold"), background="#eaf0f6", foreground="#28445f", padding=(7, 8))
        style.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", "#17324d")])
        style.configure("TButton", padding=(10, 7), font=("Microsoft YaHei UI", 9), background="#e8eef5", foreground="#28445f", bordercolor="#d4dee8")
        style.map("TButton", background=[("active", "#dce7f2"), ("pressed", "#cbd9e8")])
        style.configure("Accent.TButton", padding=(11, 8), font=("Microsoft YaHei UI", 9, "bold"), background="#2563eb", foreground="#ffffff", bordercolor="#2563eb")
        style.map("Accent.TButton", background=[("active", "#1d4ed8"), ("pressed", "#1e40af")], foreground=[("active", "#ffffff")])
        style.configure("Danger.TButton", padding=(10, 7), font=("Microsoft YaHei UI", 9), background="#fff1f2", foreground="#be123c", bordercolor="#fecdd3")
        style.map("Danger.TButton", background=[("active", "#ffe4e6")])
        style.configure("TLabelframe", background="#ffffff", bordercolor="#dbe5ef", relief="solid", padding=8)
        style.configure("TLabelframe.Label", background="#ffffff", font=("Microsoft YaHei UI", 10, "bold"), foreground="#28445f")
        style.configure("TNotebook", background="#f4f7fb", borderwidth=0, tabmargins=(0, 4, 0, 0))
        style.configure("TNotebook.Tab", padding=(16, 10), font=("Microsoft YaHei UI", 9, "bold"), background="#e8eef5", foreground="#52677c")
        style.map("TNotebook.Tab", background=[("selected", "#ffffff"), ("active", "#dce7f2")], foreground=[("selected", "#1d4ed8")])
        style.configure("TCombobox", padding=5, fieldbackground="#ffffff")

    def _build_ui(self):
        header = ttk.Frame(self, padding=(22, 15, 22, 15), style="Header.TFrame")
        header.pack(fill="x")
        title_block = ttk.Frame(header, style="Header.TFrame")
        title_block.pack(side="left", fill="y")
        ttk.Label(title_block, text="双智能体实验工作台", style="HeaderTitle.TLabel").pack(anchor="w")
        ttk.Label(title_block, text="DUAL-AGENT EXPERIMENT WORKBENCH  ·  数据分析 / 轨迹回放 / 结果导出", style="HeaderSub.TLabel").pack(anchor="w", pady=(3, 0))
        ttk.Label(header, text="实验结果工作台", style="HeaderSub.TLabel").pack(side="right", anchor="e", pady=(12, 0))

        toolbar = ttk.Frame(self, padding=(18, 12, 18, 10))
        toolbar.pack(fill="x")
        actions = [
            ("导入批量 CSV", self.load_csv, "Accent.TButton"),
            ("导入文件夹", self.scan_folder, "Accent.TButton"),
            ("导入 ZIP", self.load_zip, "TButton"),
            ("导出明细 CSV", self.export_details, "TButton"),
            ("导出 Excel 报告", self.export_xlsx, "TButton"),
            ("清空当前数据", self.clear_data, "Danger.TButton"),
        ]
        for text, command, style_name in actions:
            ttk.Button(toolbar, text=text, command=command, style=style_name).pack(side="left", padx=(0, 8))

        filterbar = ttk.LabelFrame(self, text="快速筛选", padding=(12, 9))
        filterbar.pack(fill="x", padx=18, pady=(0, 8))
        self.algo_var = tk.StringVar(value="全部算法组合")
        self.category_var = tk.StringVar(value="全部地图类型")
        self.initial_mode_var = tk.StringVar(value="全部初始方式")
        self.status_var = tk.StringVar(value="全部状态")
        self.search_var = tk.StringVar()

        ttk.Label(filterbar, text="算法组合").pack(side="left")
        self.algo_box = ttk.Combobox(filterbar, textvariable=self.algo_var, state="readonly", width=18)
        self.algo_box.pack(side="left", padx=(5, 12)); self.algo_box.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())
        ttk.Label(filterbar, text="初始方式").pack(side="left")
        self.initial_mode_box = ttk.Combobox(filterbar, textvariable=self.initial_mode_var, state="readonly", width=12)
        self.initial_mode_box.pack(side="left", padx=(5, 12)); self.initial_mode_box.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())
        ttk.Label(filterbar, text="地图类型").pack(side="left")
        self.category_box = ttk.Combobox(filterbar, textvariable=self.category_var, state="readonly", width=15)
        self.category_box.pack(side="left", padx=(5, 12)); self.category_box.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())
        ttk.Label(filterbar, text="状态").pack(side="left")
        self.status_box = ttk.Combobox(filterbar, textvariable=self.status_var, state="readonly", width=7)
        self.status_box.pack(side="left", padx=(5, 12)); self.status_box.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())
        ttk.Label(filterbar, text="地图 / Run ID").pack(side="left")
        entry = ttk.Entry(filterbar, textvariable=self.search_var, width=12); entry.pack(side="left", padx=5)
        entry.bind("<Return>", lambda _e: self._apply_filters())
        ttk.Button(filterbar, text="应用筛选", command=self._apply_filters, style="Accent.TButton").pack(side="left", padx=(7, 4))
        ttk.Button(filterbar, text="重置", command=self._reset_filters).pack(side="left", padx=4)

        self.source_label = ttk.Label(self, text="尚未导入实验数据", style="Sub.TLabel", padding=(20, 2, 20, 9))
        self.source_label.pack(fill="x")
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        self.pages = {}
        page_defs = [
            ("overview", "总览"), ("maps", "地图分析"), ("algorithms", "算法对比"),
            ("initial", "初始方式分析"), ("god", "GOD 基准"), ("details", "实验明细"), ("quality", "数据质量"),
        ]
        for key, title in page_defs:
            page = ScrollableFrame(self.notebook)
            self.pages[key] = page.inner
            self.notebook.add(page, text=title)
        self._build_overview()
        self._build_maps()
        self._build_algorithms()
        self._build_initial_modes()
        self._build_god()
        self._build_details()
        self._build_quality()
        footer = ttk.Label(self, text="统计口径：成功率以状态明确的实验为分母；平均 steps/2N 仅统计成功实验；OGR 仅在 GOD 基准严格匹配时计算。", style="Sub.TLabel", padding=(14, 7))
        footer.pack(fill="x")

    def _kpi_card(self, parent, title, key, col):
        frame = ttk.LabelFrame(parent, text=title, padding=12)
        frame.grid(row=0, column=col, sticky="nsew", padx=5, pady=4)
        label = ttk.Label(frame, text="--", style="KPIValue.TLabel")
        label.pack(pady=8)
        self.kpi_labels[key] = label
        parent.columnconfigure(col, weight=1)

    def _chart_block(self, parent, title, height=3.8):
        box = ttk.LabelFrame(parent, text=title, padding=8)
        box.pack(fill="x", expand=True, pady=7)
        fig = Figure(figsize=(10.4, height), dpi=100, constrained_layout=True)
        fig.patch.set_facecolor("#ffffff")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#ffffff")
        canvas = FigureCanvasTkAgg(fig, master=box)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        return fig, ax, canvas

    def _build_overview(self):
        p = self.pages["overview"]
        kpis = ttk.Frame(p); kpis.pack(fill="x", pady=(0, 6)); self.kpi_labels = {}
        for i, (key, title) in enumerate([("total", "实验总数"), ("success_rate", "总体成功率"), ("mean_efficiency", "平均汇合效率"), ("mean_success_steps", "平均成功步数"), ("mean_runtime", "平均运行时间")]):
            self._kpi_card(kpis, title, key, i)
        self.overview_success = self._chart_block(p, "不同算法组合：成功率对比")
        self.overview_eff = self._chart_block(p, "不同算法组合：平均汇合效率（误差线为标准差）")
        self.overview_map = self._chart_block(p, "不同地图：平均汇合效率")
        self.overview_ogr = self._chart_block(p, "不同算法组合：相对最优汇合步数比（OGR）")

    def _build_maps(self):
        p = self.pages["maps"]
        self.map_success = self._chart_block(p, "逐地图成功率")
        self.map_eff = self._chart_block(p, "逐地图平均汇合效率（仅成功实验；误差线为标准差）")
        self.map_ogr = self._chart_block(p, "逐地图相对最优汇合步数比")
        cols = ("map", "category", "size", "runs", "success", "eff", "sd", "median", "min", "max", "ogr")
        heads = ("地图", "类型", "尺寸", "实验数", "成功率", "平均 steps/2n", "标准差", "中位数", "最小值", "最大值", "平均 OGR")
        self.map_tree = self._make_tree(p, cols, heads, height=12)

    def _build_algorithms(self):
        p = self.pages["algorithms"]
        self.algo_success = self._chart_block(p, "算法组合成功率")
        self.algo_eff = self._chart_block(p, "算法组合平均汇合效率（仅成功实验）")
        self.algo_ogr = self._chart_block(p, "算法组合平均 OGR（仅成功且匹配 GOD 基准）")
        cols = ("group", "runs", "success", "failure", "rate", "eff", "sd", "steps", "ogr", "ogr_sd")
        heads = ("算法组合", "实验数", "成功", "失败", "成功率", "平均 steps/2n", "效率标准差", "平均成功步数", "平均 OGR", "OGR 标准差")
        self.algo_tree = self._make_tree(p, cols, heads, height=12)
        self.algo_tree_headings = dict(zip(cols, heads))
        self.algo_sort_defaults = {
            "group": False, "runs": True, "success": True, "failure": False,
            "rate": True, "eff": False, "sd": False, "steps": False,
            "ogr": False, "ogr_sd": False,
        }
        self.algo_sort_fields = {
            "group": "group", "runs": "total", "success": "successes",
            "failure": "failures", "rate": "success_rate",
            "eff": "mean_efficiency", "sd": "std_efficiency",
            "steps": "mean_success_steps", "ogr": "mean_ogr",
            "ogr_sd": "std_ogr",
        }
        self.algo_sort_column = None
        self.algo_sort_descending = None
        self._algo_summary_rows = []
        for column in cols:
            self.algo_tree.heading(
                column,
                command=lambda col=column: self._sort_algo_summary(col),
            )

    def _build_initial_modes(self):
        p = self.pages["initial"]
        ttk.Label(
            p,
            text="按 A、B 两个智能体的初始朝向组合分组。组合名称采用 A_B 格式，例如 up_down；本页统计会同步遵循顶部的算法、地图类型、状态和初始方式筛选。",
            style="Sub.TLabel", wraplength=1180,
        ).pack(fill="x", pady=(0, 8))

        kpis = ttk.Frame(p)
        kpis.pack(fill="x", pady=(0, 6))
        self.initial_kpi_labels = {}
        for col, (key, title) in enumerate([
            ("mode_count", "初始方式组合数"),
            ("known_runs", "朝向完整的实验数"),
            ("largest_mode", "样本最多的组合"),
            ("best_mode", "当前最高成功率"),
        ]):
            card = ttk.LabelFrame(kpis, text=title, padding=10)
            card.grid(row=0, column=col, sticky="nsew", padx=5, pady=4)
            value = ttk.Label(card, text="--", style="KPIValue.TLabel")
            value.pack(pady=8)
            self.initial_kpi_labels[key] = value
            kpis.columnconfigure(col, weight=1)

        self.initial_mode_success = self._chart_block(p, "不同初始方式：汇合成功率", height=3.5)
        self.initial_mode_eff = self._chart_block(p, "不同初始方式：平均汇合效率（仅成功实验；误差线为标准差）", height=3.5)
        self.initial_mode_steps = self._chart_block(p, "不同初始方式：平均成功汇合步数", height=3.5)
        self.initial_mode_ogr = self._chart_block(p, "不同初始方式：相对 GOD 最优步数比（OGR）", height=3.5)

        heat_box = ttk.LabelFrame(p, text="A 初始朝向 × B 初始朝向：成功率矩阵", padding=8)
        heat_box.pack(fill="x", expand=True, pady=7)
        heat_fig = Figure(figsize=(7.8, 4.6), dpi=100, constrained_layout=True)
        heat_fig.patch.set_facecolor("#ffffff")
        heat_ax = heat_fig.add_subplot(111)
        self.initial_heading_heatmap = (heat_fig, heat_ax, FigureCanvasTkAgg(heat_fig, master=heat_box))
        self.initial_heading_heatmap[2].get_tk_widget().pack(fill="both", expand=True)

        summary_box = ttk.LabelFrame(p, text="初始方式汇总", padding=8)
        summary_box.pack(fill="both", expand=True, pady=(7, 4))
        cols = ("mode", "a_heading", "b_heading", "runs", "success", "failure", "unknown", "rate", "rate_ci", "steps", "eff", "eff_sd", "ogr", "ogr_n")
        heads = ("初始方式", "A 朝向", "B 朝向", "实验数", "成功", "失败", "未知", "成功率", "成功率 95% CI", "平均成功步数", "平均 steps/2N", "效率标准差", "平均 OGR", "OGR 样本")
        self.initial_mode_tree = self._make_tree(summary_box, cols, heads, height=9)
        self.initial_mode_tree.bind("<<TreeviewSelect>>", self._on_initial_mode_select)

        detail_box = ttk.LabelFrame(p, text="按初始方式查看 Run 明细", padding=8)
        detail_box.pack(fill="both", expand=True, pady=(7, 4))
        detail_filter = ttk.Frame(detail_box)
        detail_filter.pack(fill="x", pady=(0, 5))
        ttk.Label(detail_filter, text="查看组合").pack(side="left")
        self.initial_detail_mode_var = tk.StringVar(value="全部初始方式")
        self.initial_detail_mode_box = ttk.Combobox(detail_filter, textvariable=self.initial_detail_mode_var, state="readonly", width=20)
        self.initial_detail_mode_box.pack(side="left", padx=7)
        self.initial_detail_mode_box.bind("<<ComboboxSelected>>", lambda _e: self._update_initial_detail_table())
        ttk.Button(detail_filter, text="导出该组合明细", command=self.export_initial_mode_details).pack(side="left", padx=5)
        ttk.Label(detail_filter, text="缺失朝向的历史记录会归入“未知初始方式”，不会自动推断。", style="Sub.TLabel").pack(side="left", padx=10)
        detail_cols = ("mode", "map", "algo", "start_seed", "algo_seed", "status", "steps", "eff", "ogr")
        detail_heads = ("初始方式", "地图", "算法组合", "起点种子", "算法种子", "状态", "汇合步数", "steps/2N", "OGR")
        self.initial_detail_tree = self._make_tree(detail_box, detail_cols, detail_heads, height=12)
        self._register_detail_table(
            "initial", self.initial_detail_tree,
            {"mode": "initial_mode_label", "map": "map_name", "algo": "algorithm_pair_label",
             "start_seed": "start_seed", "algo_seed": "algorithm_seed", "status": "status",
             "steps": "steps", "eff": "efficiency", "ogr": "optimality_gap_ratio"},
            {"start_seed", "algo_seed", "steps", "eff", "ogr"},
            lambda r: (r.get("initial_mode_label"), r.get("map_name"), r.get("algorithm_pair_label"),
                       r.get("start_seed"), r.get("algorithm_seed"), r.get("status"),
                       self._num(r.get("steps")), self._num(r.get("efficiency")),
                       self._num(r.get("optimality_gap_ratio"))),
        )

    def _build_god(self):
        p = self.pages["god"]
        actions = ttk.LabelFrame(p, text="GOD 基准数据导入与管理", padding=10); actions.pack(fill="x", pady=6)
        ttk.Button(actions, text="导入 GOD 实验文件夹", command=self.import_god_folder).pack(side="left", padx=4)
        ttk.Button(actions, text="导入 GOD 批量 CSV", command=self.import_god_csv).pack(side="left", padx=4)
        ttk.Button(actions, text="加载已有基准库 CSV", command=self.load_god_index).pack(side="left", padx=4)
        ttk.Button(actions, text="保存基准库", command=self.save_god_index_dialog).pack(side="left", padx=4)
        ttk.Button(actions, text="导出当前匹配结果", command=self.export_ogr_details).pack(side="left", padx=4)
        self.god_status = ttk.Label(p, text="尚未导入 GOD 基准。", style="Sub.TLabel", padding=8); self.god_status.pack(fill="x")
        self.god_info = tk.Text(p, height=7, wrap="word", font=("Microsoft YaHei UI", 9), padx=10, pady=8)
        self.god_info.pack(fill="x", pady=5); self.god_info.configure(state="disabled")
        cols = ("map", "fingerprint", "a", "b", "optimal", "pair", "source")
        heads = ("地图", "地图指纹（前 12 位）", "A 初始位置", "B 初始位置", "GOD 最优步数", "最优终点组合", "来源 Run")
        self.god_tree = self._make_tree(p, cols, heads, height=15)

    def _build_details(self):
        p = self.pages["details"]
        top = ttk.Frame(p)
        top.pack(fill="x", pady=5)
        ttk.Label(
            top,
            text="双击实验记录即可回放双方运动轨迹；点击列名可排序。成功实验以绿色显示，失败实验以红色显示。",
            style="Sub.TLabel",
        ).pack(side="left", fill="x", expand=True)
        ttk.Button(top, text="查看选中轨迹", style="Accent.TButton", command=self.open_selected_trajectory).pack(side="right", padx=4)
        ttk.Button(top, text="比较条件与指标", command=self.compare_selected_detail_metrics).pack(side="right", padx=4)
        ttk.Button(top, text="比较选中实验", command=self.compare_selected_details).pack(side="right", padx=4)
        # Keep the table focused on identifying the run and comparing outcomes.
        # Detailed algorithm configuration and raw heading/N/status columns remain
        # available in the source metadata and other analysis views.
        cols = (
            "map", "category", "size", "algo", "mode", "steps", "max_steps",
            "eff", "algo_seed", "start_seed", "god", "ogr", "runtime",
        )
        heads = (
            "地图", "地图类型", "尺寸", "算法组合", "初始方式", "实际步数", "步数上限",
            "steps/2N", "算法随机种子", "起点随机种子", "GOD 最优步数", "OGR", "耗时(s)",
        )
        self.detail_tree = self._make_tree(p, cols, heads, height=24)
        self._register_detail_table(
            "main", self.detail_tree,
            {
                "map": "map_name", "category": "map_category", "size": "map_size_sort",
                "algo": "algorithm_pair_label", "mode": "initial_mode_label", "steps": "steps",
                "max_steps": "max_steps", "eff": "efficiency", "algo_seed": "algorithm_seed_sort",
                "start_seed": "start_seed_sort", "god": "god_optimal_steps",
                "ogr": "optimality_gap_ratio", "runtime": "elapsed_seconds",
            },
            {"size", "steps", "max_steps", "eff", "algo_seed", "start_seed", "god", "ogr", "runtime"},
            lambda r: (
                r.get("map_name"), r.get("map_category"), self._size_text(r.get("map_width"), r.get("map_height")),
                r.get("algorithm_pair_label"), r.get("initial_mode_label"), self._integer_text(r.get("steps")),
                self._integer_text(r.get("max_steps")), self._num(r.get("efficiency")),
                r.get("algorithm_seed_label", "—"), self._integer_text(r.get("start_seed")),
                self._integer_text(r.get("god_optimal_steps")), self._num(r.get("optimality_gap_ratio")),
                self._num(r.get("elapsed_seconds")),
            ),
        )
        detail_widths = {
            "map": 185, "category": 105, "size": 82, "algo": 255, "mode": 125,
            "steps": 95, "max_steps": 105, "eff": 100, "algo_seed": 150,
            "start_seed": 115, "god": 110, "ogr": 90, "runtime": 95,
        }
        for column, width in detail_widths.items():
            self.detail_tree.column(column, width=width, minwidth=70)

    def compare_selected_details(self):
        selected = self.detail_tree.selection()
        if len(selected) != 2:
            messagebox.showinfo(
                "\u5b9e\u9a8c\u540c\u6b65\u5bf9\u6bd4",
                "\u8bf7\u6070\u597d\u9009\u62e9\u4e24\u6761\u5b9e\u9a8c\u8bb0\u5f55\u3002",
                parent=self,
            )
            return
        rows = [self._detail_tables["main"]["iid_map"][iid] for iid in selected
                if iid in self._detail_tables["main"]["iid_map"]]
        if len(rows) != 2:
            return

        run_dirs = []
        for row in rows:
            run_dir = self._locate_replay_run(row)
            if run_dir is None:
                return
            row["run_directory"] = str(run_dir)
            run_dirs.append(run_dir)

        try:
            viewer = ExperimentComparisonReplayWindow(
                self, run_dirs, records=rows,
                on_close=lambda: self._remove_replay_window(viewer),
            )
            self._replay_windows.append(viewer)
        except Exception as exc:
            messagebox.showerror("\u6253\u5f00\u540c\u6b65\u5730\u56fe\u5bf9\u6bd4\u5931\u8d25", str(exc), parent=self)

    def compare_selected_detail_metrics(self):
        selected = self.detail_tree.selection()
        if len(selected) < 2 or len(selected) > 4:
            messagebox.showinfo(
                "\u5b9e\u9a8c\u540c\u6b65\u5bf9\u6bd4",
                "\u8bf7\u9009\u62e9 2\u20134 \u6761\u5b9e\u9a8c\u8bb0\u5f55\u3002",
                parent=self,
            )
            return
        rows = [self._detail_tables["main"]["iid_map"][iid] for iid in selected
                if iid in self._detail_tables["main"]["iid_map"]]
        if len(rows) < 2:
            return
        win = tk.Toplevel(self)
        win.title("\u5b9e\u9a8c\u6761\u4ef6\u4e0e\u7ed3\u679c\u5bf9\u6bd4")
        win.geometry("1180x620")
        win.minsize(900, 440)
        win.transient(self)
        frame = ttk.Frame(win, padding=10)
        frame.pack(fill="both", expand=True)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        columns = [f"run{i + 1}" for i in range(len(rows))]
        tree = ttk.Treeview(frame, columns=columns, show="tree headings")
        tree.heading("#0", text="\u5bf9\u6bd4\u9879\u76ee")
        tree.column("#0", width=145, minwidth=120, stretch=False)
        for index, row in enumerate(rows):
            title = f"{row.get('map_name', '\u5730\u56fe')} | {row.get('algorithm_pair_label', '\u7b97\u6cd5\u7ec4\u5408')}"
            tree.heading(columns[index], text=title)
            tree.column(columns[index], width=max(220, 880 // len(rows)), minwidth=180, anchor="center")
        fields = [
            ("\u5730\u56fe\u7c7b\u578b", lambda r: r.get("map_category")),
            ("\u5730\u56fe\u5c3a\u5bf8", lambda r: self._size_text(r.get("map_width"), r.get("map_height"))),
            ("\u7b97\u6cd5\u7ec4\u5408", lambda r: r.get("algorithm_pair_label")),
            ("\u5173\u952e\u53c2\u6570", lambda r: r.get("algorithm_parameters_label")),
            ("\u521d\u59cb\u65b9\u5f0f", lambda r: r.get("initial_mode_label")),
            ("A \u521d\u59cb\u671d\u5411", lambda r: self._heading_display(r.get("agent_a_initial_heading"))),
            ("B \u521d\u59cb\u671d\u5411", lambda r: self._heading_display(r.get("agent_b_initial_heading"))),
            ("\u7ed3\u679c\u72b6\u6001", lambda r: r.get("status")),
            ("\u5b9e\u9645\u6b65\u6570", lambda r: self._integer_text(r.get("steps"))),
            ("\u5171\u540c\u8fde\u901a\u533a\u57df N", lambda r: self._integer_text(r.get("common_component_size_n"))),
            ("2N", lambda r: self._integer_text(r.get("two_n_steps"))),
            ("\u6b65\u6570\u4e0a\u9650", lambda r: self._integer_text(r.get("max_steps"))),
            ("steps/2N", lambda r: self._num(r.get("efficiency"))),
            ("\u7b97\u6cd5\u968f\u673a\u79cd\u5b50", lambda r: r.get("algorithm_seed_label", "—")),
            ("\u8d77\u70b9\u968f\u673a\u79cd\u5b50", lambda r: self._integer_text(r.get("start_seed"))),
            ("GOD", lambda r: self._integer_text(r.get("god_optimal_steps"))),
            ("OGR", lambda r: self._num(r.get("optimality_gap_ratio"))),
            ("\u8017\u65f6(s)", lambda r: self._num(r.get("elapsed_seconds"))),
        ]
        for label, getter in fields:
            values = []
            for row in rows:
                value = getter(row)
                values.append(str(value if value not in (None, "") else "—"))
            tree.insert("", "end", text=label, values=tuple(values))
        ys = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        ttk.Label(
            win,
            text="\u63d0\u793a\uff1a\u6700\u591a\u540c\u65f6\u6bd4\u8f83 2\u20134 \u6761\u5b9e\u9a8c\u3002\u540c\u6b65\u5730\u56fe\u5bf9\u6bd4\u8bf7\u9009\u62e9\u4e24\u6761\u5e76\u70b9\u51fb\u201c\u6bd4\u8f83\u9009\u4e2d\u5b9e\u9a8c\u201d\u3002",
            style="Sub.TLabel",
        ).pack(anchor="w", padx=12, pady=(0, 10))

    def _build_quality(self):
        p = self.pages["quality"]
        self.quality_text = tk.Text(p, wrap="word", font=("Microsoft YaHei UI", 10), padx=14, pady=12, height=35)
        self.quality_text.pack(fill="both", expand=True)
        self.quality_text.configure(state="disabled")

    def _make_tree(self, parent, columns, headings, height=16):
        holder = ttk.Frame(parent); holder.pack(fill="both", expand=True, pady=7)
        tree = ttk.Treeview(holder, columns=columns, show="headings", height=height)
        tree.tag_configure("row_even", background="#ffffff")
        tree.tag_configure("row_odd", background="#f7f9fc")
        tree.tag_configure("success", foreground="#15803d")
        tree.tag_configure("failure", foreground="#dc2626")
        for col, heading in zip(columns, headings):
            tree.heading(col, text=heading)
            tree.column(col, width=125, minwidth=82, anchor="center")
        ys = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        xs = ttk.Scrollbar(holder, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tree.grid(row=0, column=0, sticky="nsew"); ys.grid(row=0, column=1, sticky="ns"); xs.grid(row=1, column=0, sticky="ew")
        holder.rowconfigure(0, weight=1); holder.columnconfigure(0, weight=1)
        return tree

    def _read_position(self, value):
        if value in (None, ""):
            return "--"
        if isinstance(value, str):
            import json
            try: value = json.loads(value)
            except json.JSONDecodeError: return value
        if isinstance(value, (list, tuple)) and len(value) >= 2:
            return f"({value[0]}, {value[1]})"
        return str(value)

    def load_csv(self):
        path = filedialog.askopenfilename(title="选择批量实验汇总 CSV", filetypes=[("CSV 文件", "*.csv")])
        if path:
            rows, warnings = read_batch_csv(path)
            self._add_rows(rows, warnings, path)
            # GOD/GOD rows are useful twice: as ordinary experiment records and
            # as the oracle baseline for OGR. Detect them automatically so users
            # do not need to import the same CSV a second time on the GOD page.
            god_rows, god_warnings = read_god_baselines_from_csv(path, warn_if_no_god=False)
            if god_rows:
                self._merge_baselines(god_rows, god_warnings, path)
                messagebox.showinfo(
                    "GOD 基准自动导入",
                    f"检测到并导入 {len(god_rows)} 条 GOD/GOD 基准。\n"
                    "这些记录也已作为普通实验数据导入，可用于计算其他算法的 OGR。",
                    parent=self,
                )
            elif god_warnings:
                self.baseline_warnings.extend(god_warnings)
                self._update_god_page()

    def scan_folder(self):
        path = filedialog.askdirectory(title="选择 results/experiments、results/verification 或实验结果根目录")
        if path:
            root = Path(path).expanduser().resolve()
            rows, warnings = read_experiment_folder(root)
            warnings = [w for w in warnings if "No experiment_metadata.json records found" not in w]
            god_rows, god_warnings = read_god_baselines_from_folder(root)
            warnings.extend(god_warnings)
            for csv_path in sorted(root.rglob("*.csv")):
                if not looks_like_batch_csv(csv_path):
                    continue
                csv_rows, csv_warnings = read_batch_csv(csv_path)
                rows.extend(csv_rows); warnings.extend(csv_warnings)
                csv_god_rows, csv_god_warnings = read_god_baselines_from_csv(csv_path, warn_if_no_god=False)
                god_rows.extend(csv_god_rows); warnings.extend(csv_god_warnings)
            rows, _ = deduplicate_records(rows)
            if not rows:
                messagebox.showwarning("没有找到实验", "所选目录中没有找到实验元数据或可识别的批量/验证汇总 CSV。", parent=self)
                return
            self._add_rows(rows, warnings, path)
            if god_rows:
                self._merge_baselines(god_rows, [], path)
                messagebox.showinfo("GOD 基准自动导入", f"检测到并导入 {len(god_rows)} 条 GOD/GOD 基准。", parent=self)

    def load_zip(self):
        path = filedialog.askopenfilename(
            title="选择 ZIP 实验结果包",
            filetypes=[("ZIP 文件", "*.zip"), ("所有文件", "*.*")],
        )
        if not path:
            return
        temp = tempfile.TemporaryDirectory(prefix="dual_agent_workbench_")
        root = Path(temp.name).resolve()
        try:
            with zipfile.ZipFile(path) as archive:
                members = archive.infolist()
                total_size = sum(item.file_size for item in members)
                if total_size > 20 * 1024 * 1024 * 1024:
                    raise ValueError("ZIP 解压后超过 20 GB，为避免意外占满磁盘，已取消导入。")
                for member in members:
                    destination = (root / member.filename).resolve()
                    if destination != root and root not in destination.parents:
                        raise ValueError(f"ZIP 包含不安全路径：{member.filename}")
                archive.extractall(root)
            # A result ZIP may contain either full Run folders, compact batch CSVs,
            # or both. Read only compact metadata and recognized summary CSVs;
            # never parse trajectory/step CSVs as experiment summaries.
            rows, warnings = read_experiment_folder(root)
            warnings = [w for w in warnings if "No experiment_metadata.json records found" not in w]
            baseline_rows, folder_baseline_warnings = read_god_baselines_from_folder(root)
            warnings.extend(folder_baseline_warnings)
            for csv_path in sorted(root.rglob("*.csv")):
                if not looks_like_batch_csv(csv_path):
                    continue
                csv_rows, csv_warnings = read_batch_csv(csv_path)
                rows.extend(csv_rows)
                warnings.extend(csv_warnings)
                god_rows, god_warnings = read_god_baselines_from_csv(csv_path, warn_if_no_god=False)
                baseline_rows.extend(god_rows)
                warnings.extend(god_warnings)
            # Folder metadata remains the preferred source when the archive has
            # both per-run records and a matching batch summary.
            rows, _ = deduplicate_records(rows)
            if not rows:
                temp.cleanup()
                messagebox.showwarning("没有找到实验", "ZIP 中没有找到实验元数据文件或可识别的批量/验证汇总 CSV。", parent=self)
                return
            self._import_temp_dirs.append(temp)
            self._add_rows(rows, warnings, path)
            if baseline_rows:
                self._merge_baselines(baseline_rows, [], path)
                messagebox.showinfo(
                    "GOD 基准自动导入",
                    f"ZIP 中检测到并导入 {len(baseline_rows)} 条 GOD/GOD 基准。",
                    parent=self,
                )
        except Exception as exc:
            temp.cleanup()
            messagebox.showerror("ZIP 导入失败", str(exc), parent=self)

    def _add_rows(self, rows, warnings, source):
        self.records.extend(rows)
        self.records, removed = deduplicate_records(self.records)
        self.warnings.extend(warnings); self.sources.append(str(source))
        self._refresh_all()
        self.source_label.configure(text=f"已导入 {len(self.records)} 条唯一 Run；本次合并重复 Run ID：{removed}；警告：{len(warnings)}；数据源：{' | '.join(self.sources[-3:])}")

    def import_god_folder(self):
        from core.god_baselines import read_god_baselines_from_folder
        path = filedialog.askdirectory(title="选择包含 GOD 实验 Run 的 results/experiments 文件夹")
        if not path: return
        rows, warnings = read_god_baselines_from_folder(path)
        self._merge_baselines(rows, warnings, path)

    def import_god_csv(self):
        from core.god_baselines import read_god_baselines_from_csv
        path = filedialog.askopenfilename(title="选择包含 GOD/GOD 实验的批量汇总 CSV", filetypes=[("CSV 文件", "*.csv")])
        if not path: return
        rows, warnings = read_god_baselines_from_csv(path)
        self._merge_baselines(rows, warnings, path)

    def load_god_index(self):
        path = filedialog.askopenfilename(title="选择 GOD 基准库 CSV", filetypes=[("CSV 文件", "*.csv")])
        if not path: return
        rows, warnings = load_baseline_csv(path)
        self.baselines = rows; self.baseline_warnings.extend(warnings); self.baseline_sources.append(path)
        self._persist_default_baseline(); self._refresh_all()

    def _merge_baselines(self, rows, warnings, source):
        before = len(self.baselines)
        self.baselines = deduplicate_baselines(self.baselines + rows)
        self.baseline_warnings.extend(warnings); self.baseline_sources.append(str(source))
        self._persist_default_baseline(); self._refresh_all()
        self.god_status.configure(text=f"本次识别 {len(rows)} 条 GOD 基准；当前有效基准 {len(self.baselines)} 条；来源：{source}")
        if warnings:
            messagebox.showwarning("GOD 基准导入提示", "\n".join(warnings[:20]))

    def _persist_default_baseline(self):
        if self.baselines:
            try: save_baseline_csv(DEFAULT_BASELINE_PATH, self.baselines)
            except OSError as exc: self.baseline_warnings.append(f"默认基准库保存失败：{exc}")

    def save_god_index_dialog(self):
        if not self.baselines:
            messagebox.showinfo("提示", "当前没有可保存的 GOD 基准。"); return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="god_baseline_index.csv", filetypes=[("CSV 文件", "*.csv")])
        if path:
            save_baseline_csv(path, self.baselines); messagebox.showinfo("保存完成", f"已保存 {len(self.baselines)} 条基准记录。")

    @staticmethod
    def _initial_mode_sort_key(label):
        order = {"up": 0, "right": 1, "down": 2, "left": 3, "未知": 4}
        if label == "未知初始方式":
            return (5, 5, str(label))
        parts = str(label).split("_", 1)
        if len(parts) != 2:
            return (6, 6, str(label))
        return (order.get(parts[0], 5), order.get(parts[1], 5), str(label))

    @staticmethod
    def _heading_display(value):
        labels = {"up": "↑ 上", "right": "→ 右", "down": "↓ 下", "left": "← 左"}
        return labels.get(value, "未知")

    def _initial_mode_summaries(self):
        grouped = {}
        for row in self.filtered:
            label = str(row.get("initial_mode_label") or "未知初始方式")
            grouped.setdefault(label, []).append(row)
        summaries = []
        for label, rows in grouped.items():
            stats = summarize(rows)
            first = rows[0]
            summaries.append({
                "group": label,
                "a_heading": first.get("agent_a_initial_heading") or "",
                "b_heading": first.get("agent_b_initial_heading") or "",
                "rows": rows,
                **stats,
                "mean_ogr": self._mean_ogr(rows),
                "std_ogr": self._std_ogr(rows),
                "ogr_n": sum(1 for r in rows if r.get("success_bool") is True and r.get("optimality_gap_ratio") is not None),
            })
        return sorted(summaries, key=lambda item: self._initial_mode_sort_key(item["group"]))

    def _reset_filters(self):
        self.algo_var.set("全部算法组合")
        self.initial_mode_var.set("全部初始方式")
        self.category_var.set("全部地图类型")
        self.status_var.set("全部状态")
        self.search_var.set("")
        self._apply_filters()

    def _apply_filters(self):
        rows = self.records
        if self.algo_var.get() != "全部算法组合": rows = [r for r in rows if r.get("algorithm_pair_label") == self.algo_var.get()]
        if self.initial_mode_var.get() != "全部初始方式": rows = [r for r in rows if r.get("initial_mode_label") == self.initial_mode_var.get()]
        if self.category_var.get() != "全部地图类型": rows = [r for r in rows if r.get("map_category") == self.category_var.get()]
        status = self.status_var.get()
        if status == "成功": rows = [r for r in rows if r.get("success_bool") is True]
        elif status == "失败": rows = [r for r in rows if r.get("success_bool") is False]
        elif status == "未知": rows = [r for r in rows if r.get("success_bool") is None]
        search = self.search_var.get().strip().lower()
        if search:
            rows = [r for r in rows if search in str(r.get("map_name", "")).lower()
                    or search in str(r.get("run_id", "")).lower()
                    or search in str(r.get("algorithm_pair_label", "")).lower()]
        self.filtered = rows; self._refresh_all(update_filters=False)

    def _refresh_all(self, update_filters=True):
        self.records, _ = attach_god_metrics(self.records, self.baselines)
        if update_filters:
            algos = sorted({r.get("algorithm_pair_label", "未知") for r in self.records})
            cats = sorted({r.get("map_category", "其他") for r in self.records})
            modes = sorted({r.get("initial_mode_label", "未知初始方式") for r in self.records}, key=self._initial_mode_sort_key)
            self.algo_box["values"] = ["全部算法组合"] + algos
            self.initial_mode_box["values"] = ["全部初始方式"] + modes
            self.category_box["values"] = ["全部地图类型"] + cats
            self.status_box["values"] = ["全部状态", "成功", "失败", "未知"]
            if self.algo_var.get() not in self.algo_box["values"]: self.algo_var.set("全部算法组合")
            if self.initial_mode_var.get() not in self.initial_mode_box["values"]: self.initial_mode_var.set("全部初始方式")
            if self.category_var.get() not in self.category_box["values"]: self.category_var.set("全部地图类型")
            self.filtered = list(self.records)
        else:
            self.filtered, _ = attach_god_metrics(self.filtered, self.baselines)
        self._update_kpis(); self._update_charts(); self._update_tables(); self._update_initial_mode_kpis(); self._update_god_page(); self._update_quality()

    def _update_kpis(self):
        s = summarize(self.filtered)
        vals = {"total": str(s["total"]), "success_rate": "--" if s["success_rate"] is None else f"{s['success_rate']:.1%}",
                "mean_efficiency": "--" if s["mean_efficiency"] is None else f"{s['mean_efficiency']:.3f}",
                "mean_success_steps": "--" if s["mean_success_steps"] is None else f"{s['mean_success_steps']:.1f}",
                "mean_runtime": "--" if s["mean_runtime"] is None else f"{s['mean_runtime']:.3f} 秒"}
        for k, v in vals.items(): self.kpi_labels[k].configure(text=v)

    @staticmethod
    def _draw_empty(ax, text):
        ax.text(.5, .5, text, ha="center", va="center", transform=ax.transAxes, color="#64748b", fontsize=11)
        ax.set_axis_off()

    @staticmethod
    def _style_ax(ax, ylabel, title):
        ax.set_title(title, fontsize=12, fontweight="bold", pad=12, color="#243b53")
        ax.set_ylabel(ylabel); ax.grid(axis="y", alpha=.22, linestyle="--"); ax.spines[["top", "right"]].set_visible(False)

    def _draw_bar(self, block, labels, values, errors=None, ylabel="", title="", percent=False):
        fig, ax, canvas = block; fig.clear(); ax = fig.add_subplot(111)
        if not labels:
            self._draw_empty(ax, "暂无符合条件的数据")
        else:
            positions = list(range(len(labels)))
            bars = ax.bar(positions, values, yerr=errors, capsize=4 if errors else 0, width=.62, color="#4d8fc4", edgecolor="#2d648f", linewidth=.6, alpha=.92)
            ax.set_xticks(positions, labels, rotation=25 if len(labels) < 8 else 45, ha="right")
            if percent: ax.set_ylim(0, 108)
            if errors is None and len(labels) <= 14:
                value_labels = [f"{value:.1f}%" if percent else f"{value:.3f}" for value in values]
                ax.bar_label(bars, labels=value_labels, padding=3, fontsize=8, color="#334e68")
            ax.margins(y=0.12)
            self._style_ax(ax, ylabel, title)
        canvas.draw_idle()

    def _update_charts(self):
        algos = group_summary(self.filtered, "algorithm_pair_label")
        self._draw_bar(self.overview_success, [r["group"] for r in algos if r["success_rate"] is not None], [r["success_rate"]*100 for r in algos if r["success_rate"] is not None], ylabel="成功率（%）", title="算法组合成功率", percent=True)
        eff = [r for r in algos if r["mean_efficiency"] is not None]
        self._draw_bar(self.overview_eff, [r["group"] for r in eff], [r["mean_efficiency"] for r in eff], [r["std_efficiency"] or 0 for r in eff], ylabel="平均步数 / 2N", title="算法组合平均汇合效率（误差线：±1 标准差）")
        maps = map_summary(self.filtered); m = [r for r in maps if r["mean_efficiency"] is not None]
        self._draw_bar(self.overview_map, [r["map_name"] for r in m], [r["mean_efficiency"] for r in m], [r["std_efficiency"] or 0 for r in m], ylabel="平均步数 / 2N", title="不同地图汇合效率")
        ogr_algo = self._ogr_group("algorithm_pair_label")
        self._draw_bar(self.overview_ogr, [r["group"] for r in ogr_algo], [r["mean_ogr"] for r in ogr_algo], [r["std_ogr"] or 0 for r in ogr_algo], ylabel="实际步数 / GOD 最优步数", title="算法组合相对最优汇合步数比（OGR）")
        self._draw_bar(self.map_success, [r["map_name"] for r in maps if r["success_rate"] is not None], [r["success_rate"]*100 for r in maps if r["success_rate"] is not None], ylabel="成功率（%）", title="逐地图成功率", percent=True)
        self._draw_bar(self.map_eff, [r["map_name"] for r in m], [r["mean_efficiency"] for r in m], [r["std_efficiency"] or 0 for r in m], ylabel="平均步数 / 2N", title="逐地图汇合效率（误差线：±1 标准差）")
        ogr_map = self._ogr_group("map_name")
        self._draw_bar(self.map_ogr, [r["group"] for r in ogr_map], [r["mean_ogr"] for r in ogr_map], [r["std_ogr"] or 0 for r in ogr_map], ylabel="实际步数 / GOD 最优步数", title="逐地图 OGR")
        self._draw_bar(self.algo_success, [r["group"] for r in algos if r["success_rate"] is not None], [r["success_rate"]*100 for r in algos if r["success_rate"] is not None], ylabel="成功率（%）", title="不同算法组合成功率", percent=True)
        self._draw_bar(self.algo_eff, [r["group"] for r in eff], [r["mean_efficiency"] for r in eff], [r["std_efficiency"] or 0 for r in eff], ylabel="平均步数 / 2N", title="不同算法组合平均汇合效率")
        self._draw_bar(self.algo_ogr, [r["group"] for r in ogr_algo], [r["mean_ogr"] for r in ogr_algo], [r["std_ogr"] or 0 for r in ogr_algo], ylabel="OGR", title="不同算法组合相对最优汇合步数比")

        mode_rows = self._initial_mode_summaries()
        mode_success = [r for r in mode_rows if r["success_rate"] is not None]
        mode_eff = [r for r in mode_rows if r["mean_efficiency"] is not None]
        mode_steps = [r for r in mode_rows if r["mean_success_steps"] is not None]
        mode_ogr = [r for r in mode_rows if r["mean_ogr"] is not None]
        self._draw_bar(self.initial_mode_success, [r["group"] for r in mode_success], [r["success_rate"] * 100 for r in mode_success], ylabel="成功率（%）", title="不同初始方式成功率", percent=True)
        self._draw_bar(self.initial_mode_eff, [r["group"] for r in mode_eff], [r["mean_efficiency"] for r in mode_eff], [r["std_efficiency"] or 0 for r in mode_eff], ylabel="平均 steps / 2N", title="不同初始方式平均汇合效率")
        self._draw_bar(self.initial_mode_steps, [r["group"] for r in mode_steps], [r["mean_success_steps"] for r in mode_steps], ylabel="平均成功步数", title="不同初始方式平均成功汇合步数")
        self._draw_bar(self.initial_mode_ogr, [r["group"] for r in mode_ogr], [r["mean_ogr"] for r in mode_ogr], [r["std_ogr"] or 0 for r in mode_ogr], ylabel="实际步数 / GOD 最优步数", title="不同初始方式平均 OGR")
        self._draw_initial_heading_heatmap()

    def _draw_initial_heading_heatmap(self):
        fig, _old_ax, canvas = self.initial_heading_heatmap
        fig.clear()
        ax = fig.add_subplot(111)
        ax.set_facecolor("#ffffff")
        directions = ["up", "right", "down", "left"]
        labels = ["↑ 上", "→ 右", "↓ 下", "← 左"]
        grouped = {}
        for row in self.filtered:
            a = row.get("agent_a_initial_heading")
            b = row.get("agent_b_initial_heading")
            if a in directions and b in directions:
                grouped.setdefault((a, b), []).append(row)
        if not grouped:
            self._draw_empty(ax, "当前筛选结果中没有完整的 A / B 初始朝向记录")
            canvas.draw_idle()
            return
        matrix = np.full((4, 4), np.nan, dtype=float)
        counts = np.zeros((4, 4), dtype=int)
        for (a, b), rows in grouped.items():
            i, j = directions.index(a), directions.index(b)
            stats = summarize(rows)
            counts[i, j] = len(rows)
            if stats["success_rate"] is not None:
                matrix[i, j] = stats["success_rate"] * 100
        image = ax.imshow(np.ma.masked_invalid(matrix), cmap="Blues", vmin=0, vmax=100, aspect="auto")
        ax.set_xticks(range(4), labels)
        ax.set_yticks(range(4), labels)
        ax.set_xlabel("B 智能体初始朝向")
        ax.set_ylabel("A 智能体初始朝向")
        ax.set_title("成功率矩阵（单元格同时显示样本量）", fontsize=11, fontweight="bold", color="#243b53", pad=10)
        ax.tick_params(length=0)
        for i in range(4):
            for j in range(4):
                if counts[i, j] == 0:
                    text = "—"
                    color = "#94a3b8"
                elif np.isnan(matrix[i, j]):
                    text = f"无有效状态\nn={counts[i, j]}"
                    color = "#475569"
                else:
                    text = f"{matrix[i, j]:.1f}%\nn={counts[i, j]}"
                    color = "#ffffff" if matrix[i, j] >= 58 else "#17324d"
                ax.text(j, i, text, ha="center", va="center", color=color, fontsize=9, fontweight="bold")
        for spine in ax.spines.values():
            spine.set_visible(False)
        colorbar = fig.colorbar(image, ax=ax, fraction=0.035, pad=0.04)
        colorbar.set_label("成功率（%）")
        canvas.draw_idle()

    def _ogr_group(self, key):
        groups = {}
        for row in self.filtered:
            if row.get("success_bool") is True and row.get("optimality_gap_ratio") is not None:
                groups.setdefault(str(row.get(key) or "未知"), []).append(float(row["optimality_gap_ratio"]))
        from statistics import mean, stdev
        return [{"group": name, "mean_ogr": mean(v), "std_ogr": stdev(v) if len(v)>1 else 0.0, "n": len(v)} for name, v in sorted(groups.items())]

    def _update_initial_mode_kpis(self):
        groups = self._initial_mode_summaries()
        known_runs = sum(1 for row in self.filtered if row.get("initial_mode_complete"))
        largest = max(groups, key=lambda item: item["total"], default=None)
        eligible = [item for item in groups if item["success_rate"] is not None]
        best = max(eligible, key=lambda item: (item["success_rate"], item["total"]), default=None)
        values = {
            "mode_count": str(len(groups)),
            "known_runs": f"{known_runs} / {len(self.filtered)}",
            "largest_mode": "--" if largest is None else f"{largest['group']}  ({largest['total']})",
            "best_mode": "--" if best is None else f"{best['group']}  {best['success_rate']:.1%}",
        }
        for key, value in values.items():
            self.initial_kpi_labels[key].configure(text=value)

    def _on_initial_mode_select(self, _event=None):
        selected = self.initial_mode_tree.selection()
        if not selected:
            return
        values = self.initial_mode_tree.item(selected[0], "values")
        if values:
            mode = str(values[0])
            self.initial_detail_mode_var.set(mode)
            self._update_initial_detail_table()

    def _update_initial_detail_table(self):
        if not hasattr(self, "initial_detail_tree"):
            return
        mode = self.initial_detail_mode_var.get()
        rows = self.filtered
        if mode != "全部初始方式":
            rows = [row for row in rows if row.get("initial_mode_label") == mode]
        rows = sorted(rows, key=lambda row: (self._initial_mode_sort_key(row.get("initial_mode_label", "未知初始方式")), str(row.get("map_name")), str(row.get("run_id"))))
        self._render_detail_table("initial", rows)

    def _update_tables(self):
        maps = map_summary(self.filtered)
        self._fill_tree(self.map_tree, maps, lambda r: (r["map_name"], r["category"], self._size_text(r["width"], r["height"]), r["runs"], self._pct(r["success_rate"]), self._num(r["mean_efficiency"]), self._num(r["std_efficiency"]), self._num(r["median_efficiency"]), self._num(r["min_efficiency"]), self._num(r["max_efficiency"]), self._num(self._mean_ogr([x for x in self.filtered if x.get("map_name")==r["map_name"]]))) )
        algos = group_summary(self.filtered, "algorithm_pair_label")
        for row in algos:
            matching = [x for x in self.filtered if x.get("algorithm_pair_label") == row["group"]]
            row["mean_ogr"] = self._mean_ogr(matching)
            row["std_ogr"] = self._std_ogr(matching)
        self._algo_summary_rows = algos
        self._render_algo_summary_table()

        mode_rows = self._initial_mode_summaries()
        self._fill_tree(self.initial_mode_tree, mode_rows, lambda r: (
            r["group"], self._heading_display(r["a_heading"]), self._heading_display(r["b_heading"]),
            r["total"], r["successes"], r["failures"], r["unknown"], self._pct(r["success_rate"]),
            "--" if r["success_ci_low"] is None else f"{r['success_ci_low']:.1%}–{r['success_ci_high']:.1%}",
            self._num(r["mean_success_steps"]), self._num(r["mean_efficiency"]), self._num(r["std_efficiency"]),
            self._num(r["mean_ogr"]), r["ogr_n"]
        ))

        mode_values = ["全部初始方式"] + [r["group"] for r in mode_rows]
        self.initial_detail_mode_box["values"] = mode_values
        if self.initial_detail_mode_var.get() not in mode_values:
            self.initial_detail_mode_var.set("全部初始方式")
        self._update_initial_detail_table()

        rows = sorted(self.filtered, key=lambda r: (str(r.get("map_name")), str(r.get("algorithm_pair_label")), str(r.get("run_id"))))
        self._render_detail_table("main", rows)

    def _register_detail_table(self, key, tree, field_map, numeric_fields, converter):
        self._detail_tables[key] = {
            "tree": tree, "field_map": field_map, "numeric_fields": set(numeric_fields),
            "converter": converter, "rows": [], "sort_column": None, "descending": False,
            "iid_map": {}, "headings": {col: tree.heading(col, "text") for col in tree["columns"]},
        }
        for column in tree["columns"]:
            tree.heading(column, command=lambda k=key, c=column: self._sort_detail_table(k, c))
        tree.bind("<Double-1>", self._on_detail_double_click)

    def _render_detail_table(self, key, rows=None):
        state = self._detail_tables.get(key)
        if not state:
            return
        if rows is not None:
            state["rows"] = list(rows)
        column = state.get("sort_column")
        if column:
            field = state["field_map"].get(column)
            if field:
                state["rows"] = sort_rows(
                    state["rows"], field,
                    descending=state["descending"],
                    numeric=column in state["numeric_fields"],
                )
        tree = state["tree"]
        tree.delete(*tree.get_children())
        state["iid_map"] = {}
        for index, row in enumerate(state["rows"]):
            iid = f"{key}_{index}"
            row_tag = "row_even" if index % 2 == 0 else "row_odd"
            success = row.get("success_bool")
            status = str(row.get("status") or "").strip().lower()
            if success is True or status.startswith("success"):
                tags = (row_tag, "success")
            elif success is False or status in {"failed", "failure", "max_steps_reached", "unreachable", "no_path", "collision_failure", "timeout", "failed_timeout"}:
                tags = (row_tag, "failure")
            else:
                tags = (row_tag,)
            tree.insert("", "end", iid=iid, values=state["converter"](row), tags=tags)
            state["iid_map"][iid] = row
        for col, heading in state["headings"].items():
            marker = ""
            if col == column:
                marker = "  " + ("↓" if state["descending"] else "↑")
            tree.heading(col, text=heading + marker, command=lambda k=key, c=col: self._sort_detail_table(k, c))

    def _sort_detail_table(self, key, column):
        state = self._detail_tables.get(key)
        if not state or column not in state["field_map"]:
            return
        if state["sort_column"] == column:
            state["descending"] = not state["descending"]
        else:
            state["sort_column"] = column
            # Numeric performance/cost columns default to low-to-high; text columns to A-to-Z.
            state["descending"] = False
        self._render_detail_table(key)

    def _on_detail_double_click(self, event):
        tree = event.widget
        iid = tree.identify_row(event.y)
        if not iid:
            return
        for state in self._detail_tables.values():
            if state["tree"] is tree:
                row = state["iid_map"].get(iid)
                if row is not None:
                    tree.selection_set(iid)
                    self._open_trajectory(row)
                return

    def open_selected_trajectory(self):
        selected = self.detail_tree.selection()
        if not selected:
            messagebox.showinfo("查看轨迹", "请先在实验明细表中选择一条记录。", parent=self)
            return
        row = self._detail_tables["main"]["iid_map"].get(selected[0])
        if row is not None:
            self._open_trajectory(row)

    @staticmethod
    def _is_replayable_run(path):
        from pathlib import Path
        path = Path(path)
        return path.is_dir() and (path / "steps.jsonl").is_file() and any(
            (path / name).is_file() for name in ("map_snapshot.map", "map.map")
        )

    def _locate_replay_run(self, row):
        from pathlib import Path
        import json

        raw = str(row.get("run_directory") or "").strip()
        if raw:
            candidate = Path(raw).expanduser()
            if not candidate.is_absolute() and row.get("source_file"):
                candidate = Path(str(row["source_file"])).expanduser().resolve().parent / candidate
            if self._is_replayable_run(candidate):
                return candidate.resolve()

        from tkinter import filedialog
        chosen = filedialog.askdirectory(
            parent=self,
            title="请选择对应的 Run 文件夹，或包含多个 Run 的 experiments 根目录",
        )
        if not chosen:
            return None
        root = Path(chosen).expanduser().resolve()
        candidates = find_experiment_folders(root)
        if self._is_replayable_run(root) and root not in candidates:
            candidates.insert(0, root)
        if not candidates:
            messagebox.showwarning("未找到轨迹文件", "所选目录中没有同时包含 steps.jsonl 和地图快照的 Run 文件夹。", parent=self)
            return None

        run_id = str(row.get("run_id") or "").strip()
        map_name = str(row.get("map_name") or "").strip()
        matched = []
        for folder in candidates:
            try:
                metadata = json.loads((folder / "experiment_metadata.json").read_text(encoding="utf-8-sig"))
            except Exception:
                metadata = {}
            if run_id and str(metadata.get("run_id") or "") == run_id:
                matched.append(folder)
        if not matched and len(candidates) == 1:
            matched = candidates
        if not matched and map_name:
            for folder in candidates:
                try:
                    metadata = json.loads((folder / "experiment_metadata.json").read_text(encoding="utf-8-sig"))
                except Exception:
                    metadata = {}
                if str(metadata.get("map_name") or metadata.get("map_id") or "") == map_name:
                    matched.append(folder)
        if len(matched) == 1:
            return matched[0]
        if len(candidates) == 1:
            return candidates[0]
        messagebox.showwarning(
            "无法唯一定位 Run",
            f"在所选目录中找到 {len(candidates)} 个可回放实验，但无法唯一匹配当前明细。\n"
            "建议直接选择该实验自己的 Run 文件夹，或先通过“导入文件夹”导入 results/experiments。",
            parent=self,
        )
        return None

    def _open_trajectory(self, row):
        run_dir = self._locate_replay_run(row)
        if run_dir is None:
            return
        row["run_directory"] = str(run_dir)
        try:
            viewer = TrajectoryReplayWindow(
                self, run_dir, record=row,
                on_close=lambda: self._remove_replay_window(viewer),
            )
            self._replay_windows.append(viewer)
        except Exception as exc:
            messagebox.showerror("打开轨迹失败", str(exc), parent=self)

    def _remove_replay_window(self, viewer):
        if viewer in self._replay_windows:
            self._replay_windows.remove(viewer)

    def close(self):
        for viewer in list(self._replay_windows):
            try:
                viewer.close()
            except Exception:
                pass
        self._replay_windows.clear()
        for temp in self._import_temp_dirs:
            try:
                temp.cleanup()
            except Exception:
                pass
        self._import_temp_dirs.clear()
        self.destroy()

    def _sort_algo_summary(self, column):
        """Sort the algorithm comparison table by the selected metric."""
        if column not in self.algo_sort_defaults:
            return
        if self.algo_sort_column == column:
            self.algo_sort_descending = not self.algo_sort_descending
        else:
            self.algo_sort_column = column
            self.algo_sort_descending = self.algo_sort_defaults[column]
        self._render_algo_summary_table()

    def _render_algo_summary_table(self):
        if not hasattr(self, "algo_tree"):
            return
        column = self.algo_sort_column
        descending = self.algo_sort_descending
        rows = list(self._algo_summary_rows)
        if column:
            # Keep unavailable metrics at the bottom regardless of direction.
            field = self.algo_sort_fields[column]
            available = [row for row in rows if row.get(field) is not None]
            missing = [row for row in rows if row.get(field) is None]
            available.sort(key=lambda row: row.get(field), reverse=bool(descending))
            rows = available + missing
        for key, heading in self.algo_tree_headings.items():
            marker = ""
            if key == column:
                marker = "  " + ("\u2193" if descending else "\u2191")
            self.algo_tree.heading(
                key,
                text=heading + marker,
                command=lambda col=key: self._sort_algo_summary(col),
            )
        self._fill_tree(self.algo_tree, rows, lambda r: (
            r["group"], r["total"], r["successes"], r["failures"],
            self._pct(r["success_rate"]), self._num(r["mean_efficiency"]),
            self._num(r["std_efficiency"]), self._num(r["mean_success_steps"]),
            self._num(r["mean_ogr"]), self._num(r["std_ogr"]),
        ))

    @staticmethod
    def _mean_ogr(rows):
        from statistics import mean
        vals = [float(r["optimality_gap_ratio"]) for r in rows if r.get("success_bool") is True and r.get("optimality_gap_ratio") is not None]
        return mean(vals) if vals else None

    @staticmethod
    def _std_ogr(rows):
        from statistics import stdev
        vals = [float(r["optimality_gap_ratio"]) for r in rows if r.get("success_bool") is True and r.get("optimality_gap_ratio") is not None]
        return stdev(vals) if len(vals)>1 else (0.0 if vals else None)

    def _update_god_page(self):
        matched = sum(1 for r in self.records if r.get("god_baseline_match"))
        eligible = sum(1 for r in self.records if r.get("success_bool") is True)
        self.god_status.configure(text=f"基准库：{len(self.baselines)} 条有效记录；当前实验：{len(self.records)} 条；成功实验中已匹配：{matched}/{eligible}；未匹配或不适用：{max(0, eligible-matched)}")
        lines = ["匹配规则：地图 SHA-256 指纹 + A 初始坐标 + B 初始坐标 + 移动规则 + 汇合规则。",
                 "只有成功实验且严格匹配 GOD 基准时计算 OGR = 实际汇合步数 / GOD 最优步数。",
                 "支持 god、god_bfs、god_bfs_oracle，以及 god_R/god_L、god_bfs_oracle_R/god_bfs_oracle_L 等方向后缀。",
                 "GOD 基准可从 experiment_metadata.json、常规批量 CSV 或旧版验证 CSV 导入；导入普通 CSV/ZIP 时会自动识别 GOD/GOD 行。",
                 "CSV 有明确规则字段或 model_assumptions 时优先使用；缺失时按当前模型默认的四邻域与同格/曼哈顿距离 1 处理。",
                 "相同条件却出现不同 GOD 最优步数时，该冲突条件不会被自动纳入基准库。",
                 f"默认基准库位置：{DEFAULT_BASELINE_PATH}", "", "导入警告："] + self.baseline_warnings[-30:]
        self.god_info.configure(state="normal"); self.god_info.delete("1.0", "end"); self.god_info.insert("1.0", "\n".join(lines)); self.god_info.configure(state="disabled")
        self._fill_tree(self.god_tree, self.baselines, lambda r: (r.get("map_name"), str(r.get("map_fingerprint", ""))[:12], self._read_position(r.get("agent_a_start")), self._read_position(r.get("agent_b_start")), r.get("god_optimal_steps"), r.get("rendezvous_pair"), r.get("source_run_id")))

    def _update_quality(self):
        stats = summarize(self.filtered)
        unknown = sum(r.get("success_bool") is None for r in self.filtered)
        no_eff = sum(r.get("success_bool") is True and r.get("efficiency") is None for r in self.filtered)
        no_id = sum(not r.get("run_id") for r in self.filtered)
        matched_success = sum(r.get("success_bool") is True and r.get("god_baseline_match") for r in self.filtered)
        successful = sum(r.get("success_bool") is True for r in self.filtered)
        known_heading = sum(1 for r in self.filtered if r.get("initial_mode_complete"))
        missing_heading = len(self.filtered) - known_heading
        lines = ["数据质量检查", "="*60, f"当前导入唯一 Run：{len(self.records)}", f"当前筛选 Run：{len(self.filtered)}", f"状态明确：{stats['valid']}", f"成功：{stats['successes']}；失败：{stats['failures']}；未知：{unknown}", f"成功但缺少有效 2N/步数：{no_eff}", f"缺少 Run ID：{no_id}", f"初始朝向完整：{known_heading}；缺失或不完整：{missing_heading}", f"成功实验 GOD 基准匹配：{matched_success}/{successful}", f"成功实验 OGR 可计算：{sum(r.get('optimality_gap_ratio') is not None for r in self.filtered)}", "",
                 "统计口径", "1. 成功率 = 成功次数 / 状态明确的实验总数；失败实验计入分母。", "2. 平均汇合效率 = 成功实验 steps/2N 的均值。", "3. OGR = 成功实验实际步数 / 严格匹配的 GOD 最优步数。", "4. GOD 匹配必须同时满足地图指纹、A/B 初始位置、移动规则和汇合规则。", "5. 初始方式按 A 初始朝向 + B 初始朝向分组；缺失字段归入未知，不自动推断。", "6. 缺少地图指纹或初始位置时不进行 OGR 匹配，不按地图名称猜测。", "7. 不同数据源相同 Run ID 合并，文件夹元数据优先。", "", "导入警告"]
        lines.extend(self.warnings[-100:] or ["无实验数据导入警告。"])
        self.quality_text.configure(state="normal"); self.quality_text.delete("1.0", "end"); self.quality_text.insert("1.0", "\n".join(lines)); self.quality_text.configure(state="disabled")

    def _fill_tree(self, tree, rows, converter):
        tree.delete(*tree.get_children())
        for index, row in enumerate(rows):
            tag = "row_even" if index % 2 == 0 else "row_odd"
            tree.insert("", "end", values=converter(row), tags=(tag,))

    @staticmethod
    def _num(v): return "--" if v is None or v == "" else (f"{v:.3f}" if isinstance(v, float) else str(v))
    @staticmethod
    def _integer_text(v):
        if v is None or v == "": return "--"
        try:
            number = float(v)
            return str(int(number)) if number.is_integer() else str(number)
        except (TypeError, ValueError):
            return str(v)
    @staticmethod
    def _pct(v): return "--" if v is None else f"{v:.1%}"
    @staticmethod
    def _size_text(w, h): return "--" if w is None or h is None else f"{int(w)}×{int(h)}"

    def export_initial_mode_details(self):
        mode = self.initial_detail_mode_var.get()
        rows = self.filtered if mode == "全部初始方式" else [r for r in self.filtered if r.get("initial_mode_label") == mode]
        if not rows:
            messagebox.showinfo("提示", "当前初始方式下没有可导出的实验记录。")
            return
        safe_name = mode.replace("/", "_").replace("\\", "_")
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", initialfile=f"初始方式_{safe_name}_明细.csv",
            filetypes=[("CSV 文件", "*.csv")],
        )
        if path:
            fields = DETAIL_FIELDS + ["initial_mode_key", "initial_mode_complete"]
            export_csv(path, rows, fields)
            messagebox.showinfo("导出完成", f"已导出 {len(rows)} 条记录。\n{path}")

    def export_details(self):
        if not self.filtered: messagebox.showinfo("提示", "没有可导出的实验数据。"); return
        fields = DETAIL_FIELDS
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="实验明细.csv", filetypes=[("CSV 文件", "*.csv")])
        if path: export_csv(path, self.filtered, fields); messagebox.showinfo("导出完成", path)

    def export_ogr_details(self):
        rows = [r for r in self.filtered if r.get("optimality_gap_ratio") is not None]
        if not rows: messagebox.showinfo("提示", "当前没有可计算 OGR 的成功实验。"); return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="OGR匹配明细.csv", filetypes=[("CSV 文件", "*.csv")])
        if path: export_csv(path, rows); messagebox.showinfo("导出完成", path)

    def export_xlsx(self):
        if not self.filtered: messagebox.showinfo("提示", "没有可导出的实验数据。"); return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="实验分析报告.xlsx", filetypes=[("Excel 文件", "*.xlsx")])
        if not path: return
        try:
            mode_rows = []
            for row in self._initial_mode_summaries():
                mode_rows.append({
                    "initial_mode": row["group"],
                    "agent_a_initial_heading": row["a_heading"],
                    "agent_b_initial_heading": row["b_heading"],
                    "runs": row["total"],
                    "successes": row["successes"],
                    "failures": row["failures"],
                    "unknown_status": row["unknown"],
                    "success_rate": row["success_rate"],
                    "success_ci_low": row["success_ci_low"],
                    "success_ci_high": row["success_ci_high"],
                    "mean_success_steps": row["mean_success_steps"],
                    "mean_steps_over_2n": row["mean_efficiency"],
                    "std_steps_over_2n": row["std_efficiency"],
                    "mean_ogr": row["mean_ogr"],
                    "ogr_sample_count": row["ogr_n"],
                })
            export_excel(path, self.filtered, map_summary(self.filtered), group_summary(self.filtered, "algorithm_pair_label"), summarize(self.filtered), mode_rows)
            messagebox.showinfo("导出完成", path)
        except Exception as exc: messagebox.showerror("导出失败", str(exc))

    def clear_data(self):
        if not self.records and not self.baselines: return
        if not messagebox.askyesno("确认", "清空当前会话导入的数据和内存中的基准列表？不会删除任何原始实验文件或已保存的基准库。"):
            return
        self.records.clear(); self.filtered.clear(); self.warnings.clear(); self.sources.clear(); self.baselines.clear(); self.baseline_warnings.clear(); self.baseline_sources.clear()
        self.source_label.configure(text="尚未导入实验数据"); self._refresh_all()


def _enable_windows_dpi_awareness():
    """Ask Windows for per-monitor DPI awareness before creating Tk windows."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def main():
    _enable_windows_dpi_awareness()
    AnalyzerApp().mainloop()


if __name__ == "__main__":
    main()
