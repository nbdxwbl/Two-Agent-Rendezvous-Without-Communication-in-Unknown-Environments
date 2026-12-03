from __future__ import annotations

import tempfile
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib
matplotlib.use("TkAgg")
from matplotlib import font_manager
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from .catalog import ExperimentEntry, scan_experiment_root
from .data import ExperimentReader, ExperimentData, find_experiment_folders
from .renderer import MapRenderer
from .state import ReplayController


_CJK_FONT_PATHS = [Path("C:/Windows/Fonts/msyh.ttc"), Path("C:/Windows/Fonts/msyhbd.ttc"), Path("C:/Windows/Fonts/simhei.ttf"), Path("/System/Library/Fonts/PingFang.ttc"), Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"), Path("/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf")]
_CJK_FONT_NAME = None
for _p in _CJK_FONT_PATHS:
    if _p.is_file():
        try:
            font_manager.fontManager.addfont(str(_p)); _CJK_FONT_NAME = font_manager.FontProperties(fname=str(_p)).get_name(); break
        except Exception: pass
matplotlib.rcParams.update({"figure.dpi": 180, "savefig.dpi": 220, "font.size": 10, "axes.titlesize": 12, "axes.labelsize": 10, "xtick.labelsize": 9, "ytick.labelsize": 9, "legend.fontsize": 9, "lines.antialiased": True, "patch.antialiased": True, "text.antialiased": True, "axes.unicode_minus": False})
matplotlib.rcParams["font.sans-serif"] = ([_CJK_FONT_NAME, "DejaVu Sans"] if _CJK_FONT_NAME else ["Microsoft YaHei", "SimHei", "PingFang SC", "DejaVu Sans"])


class DualAgentViewerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("DualAgentViewer · 双智能体实验库与轨迹查看器")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(1680, max(1180, sw-50))}x{min(1020, max(780, sh-70))}")
        root.minsize(1050, 700)
        root.configure(bg="#EEF2F7")
        self.entries: list[ExperimentEntry] = []
        self.entry_by_iid: dict[str, ExperimentEntry] = {}
        self.sort_reverse: dict[str, bool] = {}
        self.roots: list[Path] = []
        self.reader = self.controller = self.data = self.renderer = self.canvas = self.toolbar = None
        self.toolbar_frame = None
        self.playing = False
        self.after_id = None
        self.temp_dirs: list[tempfile.TemporaryDirectory] = []
        self.fullscreen_views: list[dict] = []
        self.slider_guard = False
        self.speed_var = tk.StringVar(value="1x")
        self.step_var = tk.IntVar(value=0)
        self.step_text_var = tk.StringVar(value="尚未加载轨迹")
        self.status_var = tk.StringVar(value="请选择 experiments 结果根目录，或直接选择单个 Run 文件夹。")
        self.filter_map = tk.StringVar(value="全部地图")
        self.filter_algo = tk.StringVar(value="全部算法组合")
        self.search_var = tk.StringVar(value="")
        self._style()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<space>", lambda _e: self.toggle_play())
        self.root.bind("<Left>", lambda _e: self.step_by(-1))
        self.root.bind("<Right>", lambda _e: self.step_by(1))

    def _style(self):
        style = ttk.Style();
        try: style.theme_use("clam")
        except tk.TclError: pass
        style.configure("TButton", padding=(10, 7), font=("Microsoft YaHei UI", 9))
        style.configure("Accent.TButton", padding=(12, 8), font=("Microsoft YaHei UI", 9, "bold"), foreground="white", background="#2463A6")
        style.map("Accent.TButton", background=[("active", "#174D88")])
        style.configure("TLabel", font=("Microsoft YaHei UI", 9), foreground="#263445")
        style.configure("Header.TLabel", font=("Microsoft YaHei UI", 17, "bold"), foreground="#172B4D")
        style.configure("Sub.TLabel", font=("Microsoft YaHei UI", 9), foreground="#66758A")
        style.configure("Treeview", font=("Microsoft YaHei UI", 9), rowheight=30, background="white", fieldbackground="white")
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 9, "bold"), padding=7)
        style.configure("TLabelframe.Label", font=("Microsoft YaHei UI", 9, "bold"))

    def _build_ui(self):
        self.root.grid_columnconfigure(0, weight=1); self.root.grid_rowconfigure(1, weight=1)
        header = ttk.Frame(self.root, padding=(16, 12, 16, 8)); header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="DualAgentViewer", style="Header.TLabel").pack(side="left")
        ttk.Label(header, text="  实验分类管理 · 三视角轨迹回放", style="Sub.TLabel").pack(side="left", padx=10, pady=(5,0))
        actions = ttk.Frame(header); actions.pack(side="right")
        ttk.Button(actions, text="导入实验文件夹", style="Accent.TButton", command=self.import_folder).pack(side="left", padx=3)
        ttk.Button(actions, text="添加另一个目录", command=self.add_folder).pack(side="left", padx=3)
        ttk.Button(actions, text="打开 ZIP", command=self.open_zip).pack(side="left", padx=3)
        ttk.Button(actions, text="刷新目录", command=self.refresh_catalog).pack(side="left", padx=3)

        self.notebook = ttk.Notebook(self.root); self.notebook.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0,8))
        self.library_tab = ttk.Frame(self.notebook); self.replay_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.library_tab, text="  实验库 / 分类查阅  ")
        self.notebook.add(self.replay_tab, text="  地图轨迹回放  ")
        self._build_library(); self._build_replay()
        ttk.Label(self.root, textvariable=self.status_var, anchor="w", padding=(12,6), relief="sunken").grid(row=2, column=0, sticky="ew")

    def _build_library(self):
        tab = self.library_tab; tab.grid_columnconfigure(0, weight=1); tab.grid_rowconfigure(2, weight=1)
        summary = ttk.Frame(tab, padding=(10,10,10,4)); summary.grid(row=0,column=0,sticky="ew")
        self.count_var = tk.StringVar(value="实验 0 组")
        self.success_var = tk.StringVar(value="成功 0")
        self.map_count_var = tk.StringVar(value="地图 0 张")
        for var in (self.count_var,self.success_var,self.map_count_var):
            ttk.Label(summary,textvariable=var,font=("Microsoft YaHei UI",11,"bold")).pack(side="left",padx=(0,24))
        filters = ttk.LabelFrame(tab,text="分类筛选与检索",padding=9); filters.grid(row=1,column=0,sticky="ew",padx=10,pady=5)
        ttk.Label(filters,text="地图分类：").pack(side="left")
        self.map_combo=ttk.Combobox(filters,textvariable=self.filter_map,state="readonly",width=24,values=("全部地图",)); self.map_combo.pack(side="left",padx=(0,12)); self.map_combo.bind("<<ComboboxSelected>>",lambda _e:self.populate_table())
        ttk.Label(filters,text="算法组合：").pack(side="left")
        self.algo_combo=ttk.Combobox(filters,textvariable=self.filter_algo,state="readonly",width=30,values=("全部算法组合",)); self.algo_combo.pack(side="left",padx=(0,12)); self.algo_combo.bind("<<ComboboxSelected>>",lambda _e:self.populate_table())
        ttk.Label(filters,text="关键词：").pack(side="left")
        search=ttk.Entry(filters,textvariable=self.search_var,width=26); search.pack(side="left",padx=(0,8)); search.bind("<KeyRelease>",lambda _e:self.populate_table())
        ttk.Button(filters,text="清空筛选",command=self.clear_filters).pack(side="left")
        ttk.Label(filters,text="双击实验行即可打开对应地图轨迹",style="Sub.TLabel").pack(side="right")
        table_frame=ttk.Frame(tab,padding=(10,4,10,8)); table_frame.grid(row=2,column=0,sticky="nsew"); table_frame.grid_rowconfigure(0,weight=1); table_frame.grid_columnconfigure(0,weight=1)
        cols=("map","size","algorithm","params","status","steps","n","max_steps","ratio","seed","scenario_seed")
        self.tree=ttk.Treeview(table_frame,columns=cols,show="headings",selectmode="extended")
        headings={"map":"地图 / 分类","size":"尺寸","algorithm":"算法组合","params":"关键参数","status":"结果状态","steps":"实际步数","n":"N / 2N","max_steps":"步数上限","ratio":"步数 / 2N","seed":"算法种子","scenario_seed":"起点种子"}
        widths={"map":190,"size":85,"algorithm":230,"params":230,"status":110,"steps":90,"n":100,"max_steps":100,"ratio":100,"seed":100,"scenario_seed":100}
        for c in cols:
            self.tree.heading(c,text=headings[c],command=lambda col=c:self.sort_table(col))
            self.tree.column(c,width=widths[c],minwidth=65,anchor="center",stretch=(c in ("map","algorithm","params")))
        ybar=ttk.Scrollbar(table_frame,orient="vertical",command=self.tree.yview); xbar=ttk.Scrollbar(table_frame,orient="horizontal",command=self.tree.xview)
        self.tree.configure(yscrollcommand=ybar.set,xscrollcommand=xbar.set)
        self.tree.grid(row=0,column=0,sticky="nsew"); ybar.grid(row=0,column=1,sticky="ns"); xbar.grid(row=1,column=0,sticky="ew")
        self.tree.tag_configure("success",foreground="#137A4B"); self.tree.tag_configure("failed",foreground="#B42318"); self.tree.tag_configure("nogeo",foreground="#667085")
        self.tree.bind("<Double-1>",self.open_selected_run)
        foot=ttk.Frame(tab,padding=(10,0,10,8)); foot.grid(row=3,column=0,sticky="ew")
        ttk.Button(foot,text="查看选中实验轨迹",style="Accent.TButton",command=self.open_selected_run).pack(side="left")
        ttk.Button(foot,text="对比选中实验",command=self.compare_selected).pack(side="left",padx=8)
        ttk.Button(foot,text="复制实验路径",command=self.copy_selected_path).pack(side="left",padx=2)
        self.library_note=tk.StringVar(value="导入目录后，实验会按地图分类和算法组合整理；原始文件只读，不会生成或保存任何新数据。")
        ttk.Label(foot,textvariable=self.library_note,style="Sub.TLabel").pack(side="left",padx=12)

    def _build_replay(self):
        tab=self.replay_tab; tab.grid_columnconfigure(0,weight=1); tab.grid_rowconfigure(1,weight=1)
        info=ttk.LabelFrame(tab,text="实验信息",padding=(9,6)); info.grid(row=0,column=0,sticky="ew",padx=10,pady=(8,4))
        self.info_vars={k:tk.StringVar(value="尚未选择实验") for k in ("name","map","algorithms","starts","parameters","result")}
        for i,(key,label) in enumerate((("name","实验名称"),("map","地图信息"),("algorithms","算法参数"),("starts","初始条件"),("parameters","实验参数"),("result","实验结果"))):
            cell=ttk.Frame(info,padding=4); cell.grid(row=i//3,column=i%3,sticky="nsew",padx=3,pady=2); info.grid_columnconfigure(i%3,weight=1)
            ttk.Label(cell,text=label,font=("Microsoft YaHei UI",8,"bold"),foreground="#526174").pack(anchor="w")
            ttk.Label(cell,textvariable=self.info_vars[key],wraplength=450,justify="left").pack(anchor="w",fill="x",pady=(2,0))
        self.plot_frame=ttk.Frame(tab,padding=(8,2,8,0)); self.plot_frame.grid(row=1,column=0,sticky="nsew",padx=8)
        self.placeholder=ttk.Label(self.plot_frame,text="请从实验库中双击一条记录，打开对应地图和 A/B 轨迹。\n地图只在内存中显示，不会生成图片或其他文件。",anchor="center",style="Sub.TLabel"); self.placeholder.pack(fill="both",expand=True)
        controls=ttk.LabelFrame(tab,text="轨迹回放控制",padding=(10,6)); controls.grid(row=2,column=0,sticky="ew",padx=10,pady=(4,8))
        row=ttk.Frame(controls); row.pack(fill="x")
        for text,cmd in (("|< 起点",lambda:self.seek(0)),("< 上一步",lambda:self.step_by(-1))): ttk.Button(row,text=text,command=cmd).pack(side="left",padx=2)
        self.play_button=ttk.Button(row,text="播放",style="Accent.TButton",command=self.toggle_play); self.play_button.pack(side="left",padx=5)
        ttk.Button(row,text="下一步 >",command=lambda:self.step_by(1)).pack(side="left",padx=2); ttk.Button(row,text="终点 >|",command=self.seek_end).pack(side="left",padx=2)
        ttk.Label(row,text="速度：").pack(side="left",padx=(18,4)); ttk.Combobox(row,textvariable=self.speed_var,values=("0.25x","0.5x","1x","2x","5x","10x"),width=7,state="readonly").pack(side="left")
        self.slider=tk.Scale(controls,from_=0,to=0,orient="horizontal",resolution=1,showvalue=False,variable=self.step_var,command=self._on_slider,highlightthickness=0,bd=0,bg="#F0F2F5",troughcolor="#CBD5E1",activebackground="#3B82F6",sliderlength=20); self.slider.pack(fill="x",pady=(5,0))
        foot=ttk.Frame(controls); foot.pack(fill="x"); ttk.Label(foot,textvariable=self.step_text_var,style="Sub.TLabel").pack(side="left",fill="x",expand=True); ttk.Label(foot,text="空格播放/暂停 · ←/→ 单步 · Ctrl+滚轮缩放地图",style="Sub.TLabel").pack(side="right")

    def import_folder(self):
        folder=filedialog.askdirectory(title="选择 experiments 文件夹或任意实验结果根目录")
        if folder: self._scan_root(Path(folder),append=False)

    def add_folder(self):
        folder=filedialog.askdirectory(title="添加另一个实验结果目录")
        if folder: self._scan_root(Path(folder),append=True)

    def refresh_catalog(self):
        if not self.roots: return
        roots=list(self.roots); self.entries=[]
        for root in roots:
            try:
                items,warnings=scan_experiment_root(root); self.entries.extend(items)
                if warnings: self.status_var.set(f"扫描完成，{len(items)} 组记录；另有 {len(warnings)} 条提示。首条：{warnings[0]}")
            except Exception as exc: messagebox.showwarning("目录扫描失败",f"{root}\n{exc}",parent=self.root)
        self._dedupe_entries(); self._refresh_filters(); self.populate_table(); self._update_counts()

    def _scan_root(self,folder:Path,append:bool):
        try:
            items,warnings=scan_experiment_root(folder)
            if not items:
                messagebox.showwarning("没有找到实验", "目录中没有找到包含实验元数据/摘要的 Run 文件夹。",parent=self.root); return
            if not append: self.roots=[]; self.entries=[]
            if folder.resolve() not in self.roots: self.roots.append(folder.resolve())
            self.entries.extend(items); self._dedupe_entries(); self._refresh_filters(); self.populate_table(); self._update_counts()
            msg=f"已识别 {len(items)} 组实验；实验库当前共 {len(self.entries)} 组。"
            if warnings: msg+=f"\n\n有 {len(warnings)} 条记录无法回放或读取不完整，第一条提示：\n{warnings[0]}"
            self.status_var.set(msg); self.notebook.select(self.library_tab)
        except Exception as exc: messagebox.showerror("目录导入失败",str(exc),parent=self.root)

    def _dedupe_entries(self):
        by_path={str(e.run_dir.resolve()).lower():e for e in self.entries}; self.entries=sorted(by_path.values(),key=lambda e:(e.map_group.lower(),e.map_id.lower(),e.algorithm_pair.lower(),str(e.run_dir).lower()))

    def _refresh_filters(self):
        maps=["全部地图"]+sorted({e.map_group for e in self.entries}); algos=["全部算法组合"]+sorted({e.algorithm_pair for e in self.entries})
        self.map_combo["values"]=maps; self.algo_combo["values"]=algos
        if self.filter_map.get() not in maps:self.filter_map.set("全部地图")
        if self.filter_algo.get() not in algos:self.filter_algo.set("全部算法组合")

    def clear_filters(self): self.filter_map.set("全部地图"); self.filter_algo.set("全部算法组合"); self.search_var.set(""); self.populate_table()

    def populate_table(self):
        for item in self.tree.get_children(): self.tree.delete(item)
        self.entry_by_iid={}; query=self.search_var.get().strip().lower(); mfilter=self.filter_map.get(); afilter=self.filter_algo.get()
        shown=0
        for e in self.entries:
            if mfilter!="全部地图" and e.map_group!=mfilter: continue
            if afilter!="全部算法组合" and e.algorithm_pair!=afilter: continue
            blob=" ".join((e.map_id,e.algorithm_pair,e.status,e.seed,str(e.run_dir))).lower()
            if query and query not in blob: continue
            iid=f"run_{shown}"; shown+=1; self.entry_by_iid[iid]=e
            size=f"{e.metadata.get('map_width',e.metadata.get('scenario',{}).get('map_width','?'))}×{e.metadata.get('map_height',e.metadata.get('scenario',{}).get('map_height','?'))}"
            ntext=f"{e.n if e.n is not None else '-'} / {2*e.n if e.n is not None else (e.max_steps if e.max_steps is not None else '-')}"
            ratio="—" if e.ratio_2n is None else f"{e.ratio_2n:.4f}"
            elapsed="—" if e.elapsed is None else f"{e.elapsed:.3f}"
            status={True:"成功",False:"失败",None:e.status}.get(e.success,e.status)
            runid=str(e.metadata.get("run_id",e.run_dir.name))
            tag="success" if e.success is True else ("failed" if e.success is False else ("nogeo" if not e.replayable else ""))
            self.tree.insert("","end",iid=iid,values=(e.map_id,size,e.algorithm_pair,e.params,status,e.steps if e.steps is not None else "—",ntext,e.max_steps if e.max_steps is not None else "—",ratio,e.seed,e.scenario_seed),tags=(tag,) if tag else ())
        self.library_note.set(f"当前显示 {shown} / {len(self.entries)} 组。双击记录可直接查看轨迹；无 steps.jsonl 的记录仍可查阅但不能回放。")

    def _update_counts(self):
        self.count_var.set(f"实验 {len(self.entries)} 组"); self.success_var.set(f"成功 {sum(e.success is True for e in self.entries)} 组"); self.map_count_var.set(f"地图 {len({e.map_id for e in self.entries})} 张")

    def sort_table(self, column):
        rows = [(self.tree.set(iid, column), iid) for iid in self.tree.get_children("")]
        reverse = self.sort_reverse.get(column, False)
        def key(item):
            value = item[0]
            try: return (0, float(value))
            except (TypeError, ValueError): return (1, str(value).lower())
        rows.sort(key=key, reverse=reverse)
        for index, (_, iid) in enumerate(rows): self.tree.move(iid, "", index)
        self.sort_reverse[column] = not reverse

    def compare_selected(self):
        selected = self.tree.selection()
        if len(selected) < 2:
            messagebox.showinfo("实验对比", "请按住 Ctrl 或 Shift，至少选择两组实验。", parent=self.root)
            return
        entries = [self.entry_by_iid[iid] for iid in selected[:4]]
        win = tk.Toplevel(self.root); win.title("实验参数与结果对比"); win.geometry("1120x520"); win.minsize(850, 400); win.transient(self.root)
        fields = [
            ("地图", lambda e:e.map_id), ("地图分类", lambda e:e.map_group), ("地图尺寸", lambda e:f"{e.metadata.get('map_width', e.metadata.get('scenario',{}).get('map_width','?'))}×{e.metadata.get('map_height', e.metadata.get('scenario',{}).get('map_height','?'))}"),
            ("算法组合", lambda e:e.algorithm_pair), ("关键参数", lambda e:e.params), ("结果状态", lambda e:"成功" if e.success is True else ("失败" if e.success is False else e.status)),
            ("实际步数", lambda e:e.steps if e.steps is not None else "—"), ("共同连通区域 N", lambda e:e.n if e.n is not None else "—"), ("步数上限", lambda e:e.max_steps if e.max_steps is not None else "—"),
            ("步数 / 2N", lambda e:f"{e.ratio_2n:.5f}" if e.ratio_2n is not None else "—"), ("算法随机种子", lambda e:e.seed), ("起点随机种子", lambda e:e.scenario_seed)
        ]
        frame=ttk.Frame(win,padding=10); frame.pack(fill="both",expand=True); frame.grid_rowconfigure(0,weight=1); frame.grid_columnconfigure(1,weight=1)
        cols=[f"run{i+1}" for i in range(len(entries))]; tree=ttk.Treeview(frame,columns=cols,show="tree headings")
        tree.heading("#0",text="对比项目"); tree.column("#0",width=150,stretch=False)
        for i,e in enumerate(entries): tree.heading(cols[i],text=f"{e.map_id} | {e.algorithm_pair[:22]}"); tree.column(cols[i],width=max(190, min(300, 850//len(entries))),anchor="center")
        y=ttk.Scrollbar(frame,orient="vertical",command=tree.yview); x=ttk.Scrollbar(frame,orient="horizontal",command=tree.xview); tree.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        tree.grid(row=0,column=0,sticky="nsew",columnspan=2); y.grid(row=0,column=2,sticky="ns"); x.grid(row=1,column=0,sticky="ew",columnspan=2)
        for label,getter in fields: tree.insert("","end",text=label,values=tuple(str(getter(e)) for e in entries))
        ttk.Label(win,text="提示：最多同时对比 4 组；轨迹查看仍可在实验列表中双击单条记录。",style="Sub.TLabel").pack(anchor="w",padx=12,pady=(0,10))

    def copy_selected_path(self):
        selected=self.tree.selection()
        if not selected:return
        e=self.entry_by_iid[selected[0]]; self.root.clipboard_clear(); self.root.clipboard_append(str(e.run_dir)); self.status_var.set("已复制实验文件夹路径。")

    def open_selected_run(self,_event=None):
        selected=self.tree.selection()
        if not selected:return
        entry=self.entry_by_iid[selected[0]]
        if not entry.replayable:
            messagebox.showwarning("无法回放","该记录缺少 map_snapshot.map 或 steps.jsonl，无法显示轨迹。",parent=self.root); return
        try:
            self.load_experiment(entry.run_dir)
            self.notebook.select(self.replay_tab)
        except Exception as exc: messagebox.showerror("加载轨迹失败",str(exc),parent=self.root)

    def open_zip(self):
        path=filedialog.askopenfilename(title="选择 ZIP 实验包",filetypes=(("ZIP 文件","*.zip"),("全部文件","*.*")))
        if not path:return
        temp=tempfile.TemporaryDirectory(prefix="dual_agent_viewer_"); root=Path(temp.name).resolve()
        try:
            with zipfile.ZipFile(path) as z:
                for member in z.infolist():
                    dest=(root/member.filename).resolve()
                    if root!=dest and root not in dest.parents: raise ValueError("ZIP 包含不安全路径")
                z.extractall(root)
            self.temp_dirs.append(temp); self._scan_root(root,append=True)
        except Exception as exc: temp.cleanup(); messagebox.showerror("ZIP 导入失败",str(exc),parent=self.root)

    def load_experiment(self,run_dir:Path):
        self.pause(); reader=ExperimentReader(run_dir)
        old=self.reader
        data=ExperimentData(reader.run_dir,reader.metadata,reader.summary,reader.grid,reader.steps_path,reader.map_path)
        controller=ReplayController(reader)
        if self.canvas is not None:self.canvas.get_tk_widget().destroy(); self.canvas=None
        if self.toolbar is not None:self.toolbar.destroy(); self.toolbar=None
        if self.toolbar_frame is not None:self.toolbar_frame.destroy(); self.toolbar_frame=None
        if getattr(self,"toolbar_frame2",None) is not None:self.toolbar_frame2.destroy(); self.toolbar_frame2=None
        if self.placeholder is not None:self.placeholder.destroy(); self.placeholder=None
        self.data,self.reader,self.controller=data,reader,controller
        if old is not None:old.close()
        figure=Figure(figsize=(16,7.3),dpi=180,facecolor="white")
        self.renderer=MapRenderer(figure,data)
        # Keep fullscreen actions in a dedicated, prominent row ABOVE the map canvas.
        toolbar_frame=ttk.Frame(self.plot_frame); toolbar_frame.pack(fill="x",pady=(0,4)); self.toolbar_frame=toolbar_frame
        ttk.Label(toolbar_frame,text="地图查看：",font=("Microsoft YaHei UI",9,"bold")).pack(side="left",padx=(2,6))
        ttk.Button(toolbar_frame,text="三视角全屏  ⛶",style="Accent.TButton",command=lambda:self.open_fullscreen("all")).pack(side="left",padx=3,pady=2)
        ttk.Button(toolbar_frame,text="全局地图全屏",command=lambda:self.open_fullscreen("global")).pack(side="left",padx=3,pady=2)
        ttk.Button(toolbar_frame,text="A 视角全屏",command=lambda:self.open_fullscreen("a")).pack(side="left",padx=3,pady=2)
        ttk.Button(toolbar_frame,text="B 视角全屏",command=lambda:self.open_fullscreen("b")).pack(side="left",padx=3,pady=2)
        ttk.Button(toolbar_frame,text="恢复全图",command=self.renderer.reset_view).pack(side="right",padx=3,pady=2)
        ttk.Button(toolbar_frame,text="适配 A/B 探索区",command=lambda:self.renderer.fit_agent_views(self.controller.state)).pack(side="right",padx=3,pady=2)
        ttk.Label(toolbar_frame,text="双击任一地图可直接进入该视角全屏",style="Sub.TLabel").pack(side="right",padx=10)
        self.canvas=FigureCanvasTkAgg(figure,master=self.plot_frame); self.canvas.draw(); self.canvas.get_tk_widget().pack(fill="both",expand=True)
        self._bind_ctrl_wheel()
        self.canvas.mpl_connect("button_press_event", self._on_map_double_click)
        mpl_toolbar_frame=ttk.Frame(self.plot_frame); mpl_toolbar_frame.pack(fill="x"); self.toolbar_frame2=mpl_toolbar_frame
        self.toolbar=NavigationToolbar2Tk(self.canvas,mpl_toolbar_frame,pack_toolbar=False); self.toolbar.update(); self.toolbar.pack(side="left")
        self.slider.configure(from_=0,to=max(0,reader.total_records-1)); self.slider_guard=True; self.step_var.set(0); self.slider_guard=False
        self._update_info_panel(data,reader.total_records); self.seek(0)
        self.status_var.set(f"已加载 {run_dir}；原始实验数据只读，不生成任何文件。")

    @staticmethod
    def _status_text(status):
        return {"success_adjacent":"成功汇合（相邻）","success_same_cell":"成功汇合（同格）","running":"运行中","timeout":"达到步数上限","failed":"失败"}.get(str(status),str(status or "未知"))

    @staticmethod
    def _algorithm_text(name,config):
        names={"dfs":"深度优先搜索（DFS）","bfs":"广度优先搜索（BFS）","random_walk":"随机游走","god_bfs":"全知最优规划（GOD BFS）","scripted_demo":"脚本策略（静止/等待）"}
        label=names.get(str(name).lower(),str(name or "未知")); config=config if isinstance(config,dict) else {}; details=[]
        if config.get("handedness") in ("left","right"):details.append("左手规则" if config["handedness"]=="left" else "右手规则")
        if config.get("initial_heading"):details.append(f"初始朝向 {config['initial_heading']}")
        if config.get("action"):details.append(f"动作 {config['action']}")
        return label+("；"+"、".join(details) if details else "")

    def _update_info_panel(self,data,count):
        m=data.metadata;s=data.summary;sc=m.get("scenario",{}) if isinstance(m.get("scenario"),dict) else {}; a=m.get("algorithm_a_config",{});b=m.get("algorithm_b_config",{})
        w=data.width;h=data.height;free=s.get("map_free_cells",m.get("map_free_cells",sc.get("free_cell_count",int((data.grid==0).sum()))));obs=s.get("map_obstacle_cells",sc.get("blocked_cell_count",int((data.grid!=0).sum())))
        starta=m.get("agent_a_start",sc.get("agent_a_start","-"));startb=m.get("agent_b_start",sc.get("agent_b_start","-"));status=s.get("status",m.get("status","未知"));steps=s.get("steps",m.get("steps",count-1));elapsed=s.get("elapsed_seconds",m.get("elapsed_seconds"));n=m.get("common_component_size_n",sc.get("common_component_size_n"));maxs=s.get("max_steps",m.get("max_steps"))
        vals={"name":m.get("experiment_name",data.run_dir.name),"map":f"{m.get('map_id',sc.get('map_id','未知'))}  |  {w}×{h}  |  可通行 {free} 格  |  障碍 {obs} 格","algorithms":f"A：{self._algorithm_text(m.get('algorithm_a'),a)}\nB：{self._algorithm_text(m.get('algorithm_b'),b)}","starts":f"A 起点 {starta}  |  B 起点 {startb}  |  初始距离 {s.get('initial_distance',m.get('initial_distance','-'))}  |  通信：{'允许' if m.get('model_assumptions',{}).get('communication') else '无通信'}","parameters":f"N={n if n is not None else '未记录'}  |  2N={2*int(n) if n is not None else maxs}  |  步数上限={maxs}  |  算法种子={m.get('algorithm_seed','-')}  |  起点种子={sc.get('start_seed','-')}","result":f"{self._status_text(status)}  |  实际步数 {steps}  |  最终距离 {s.get('final_distance',m.get('final_distance','-'))}  |  耗时 {elapsed if elapsed is not None else '未记录'} 秒  |  JSONL {count:,} 条"}
        for k,v in vals.items():self.info_vars[k].set(str(v))

    def _step_description(self,state):
        return f"第 {state.step:,} / {self.reader.total_records-1:,} 步  |  双方距离 {state.distance if state.distance is not None else '-'}  |  A：{state.action_a} / {state.outcome_a}  |  B：{state.action_b} / {state.outcome_b}  |  {self._status_text(state.status)}"

    def _bind_ctrl_wheel(self):
        widget=self.canvas.get_tk_widget(); widget.bind("<Control-MouseWheel>",self._on_ctrl_wheel,add="+"); widget.bind("<Control-Button-4>",lambda e:self._zoom_at_pointer(e,.82),add="+"); widget.bind("<Control-Button-5>",lambda e:self._zoom_at_pointer(e,1.22),add="+")
    def _on_ctrl_wheel(self,event):return self._zoom_at_pointer(event,.82 if event.delta>0 else 1.22)
    def _zoom_at_pointer(self,event,factor):
        if self.canvas is None or self.renderer is None:return "break"
        widget=self.canvas.get_tk_widget(); ww=max(1,widget.winfo_width()); wh=max(1,widget.winfo_height())
        cw,ch=self.canvas.get_width_height(); px=event.x*cw/ww; py=(wh-event.y)*ch/wh
        for ax in self.renderer.axes:
            if ax.bbox.contains(px,py):
                # Inside an axes: zoom around the exact cursor data coordinate.
                xc,yc=ax.transData.inverted().transform((px,py)); x0,x1=ax.get_xlim(); y0,y1=ax.get_ylim()
                ax.set_xlim(xc+(x0-xc)*factor,xc+(x1-xc)*factor)
                ax.set_ylim(yc+(y0-yc)*factor,yc+(y1-yc)*factor)
                self.canvas.draw_idle(); return "break"
        # Outside map axes (legend/header/margins): do not resize axes unpredictably.
        # Use the explicit fullscreen controls when more map canvas area is needed.
        return "break"

    def _on_map_double_click(self, event):
        if not getattr(event, "dblclick", False) or event.inaxes is None:
            return
        if self.renderer is None:
            return
        views = ["global", "a", "b"] if len(self.renderer.axes) == 3 else [self.renderer.view]
        try:
            index = self.renderer.axes.index(event.inaxes)
            self.open_fullscreen(views[index])
        except (ValueError, IndexError):
            return
    def open_fullscreen(self, view="all"):
        if self.data is None or self.controller is None:
            return
        win=tk.Toplevel(self.root)
        titles={"all":"三视角地图全屏","global":"全局地图全屏","a":"AGENT_A 地图全屏","b":"AGENT_B 地图全屏"}
        win.title(titles.get(view,"地图全屏"))
        win.configure(bg="white")
        try: win.attributes("-fullscreen", True)
        except tk.TclError:
            try: win.state("zoomed")
            except tk.TclError: pass
        top=ttk.Frame(win,padding=6); top.pack(fill="x")
        ttk.Label(top,text=titles.get(view,"地图全屏"),font=("Microsoft YaHei UI",12,"bold")).pack(side="left")
        ttk.Label(top,text="A：红色圆点 / 红色实线路径    B：蓝色方点 / 蓝色实线路径    双击地图可聚焦；Ctrl+滚轮缩放",style="Sub.TLabel").pack(side="left",padx=18)
        ttk.Button(top,text="退出全屏（Esc）",command=win.destroy).pack(side="right")
        host=ttk.Frame(win); host.pack(fill="both",expand=True)
        fig=Figure(figsize=(18,9) if view=="all" else (13,10),dpi=180,facecolor="white")
        renderer=MapRenderer(fig,self.data,view=view)
        renderer.update(self.controller.state)
        canvas=FigureCanvasTkAgg(fig,master=host); canvas.draw(); canvas.get_tk_widget().pack(fill="both",expand=True)
        canvas_widget=canvas.get_tk_widget()
        canvas_widget.bind("<Control-MouseWheel>",lambda e:self._zoom_fullscreen(e,canvas,renderer,.82 if e.delta>0 else 1.22),add="+")
        canvas_widget.bind("<Control-Button-4>",lambda e:self._zoom_fullscreen(e,canvas,renderer,.82),add="+")
        canvas_widget.bind("<Control-Button-5>",lambda e:self._zoom_fullscreen(e,canvas,renderer,1.22),add="+")
        record={"window":win,"renderer":renderer,"canvas":canvas}
        self.fullscreen_views.append(record)
        def cleanup():
            if record in self.fullscreen_views:self.fullscreen_views.remove(record)
            try:
                win.destroy()
            except tk.TclError:
                pass
        # Keyboard shortcuts must be bound to the fullscreen Toplevel as well
        # as its canvas. Root-only bindings do not receive key events while a
        # child Toplevel owns keyboard focus.
        win.bind("<Left>", lambda _e: self._fullscreen_step(-1), add="+")
        win.bind("<Right>", lambda _e: self._fullscreen_step(1), add="+")
        win.bind("<space>", lambda _e: self._fullscreen_toggle_play(), add="+")
        canvas_widget.bind("<Left>", lambda _e: self._fullscreen_step(-1), add="+")
        canvas_widget.bind("<Right>", lambda _e: self._fullscreen_step(1), add="+")
        canvas_widget.bind("<space>", lambda _e: self._fullscreen_toggle_play(), add="+")
        win.bind("<Escape>", lambda _e: cleanup(), add="+")
        win.protocol("WM_DELETE_WINDOW",cleanup)
        # Give the canvas focus so the first arrow key works immediately.
        try:
            win.focus_force()
            canvas_widget.focus_set()
        except tk.TclError:
            pass
        win.after(120, lambda: canvas_widget.focus_set() if win.winfo_exists() else None)

    def _fullscreen_step(self, amount):
        """Move one record while a fullscreen map window is active."""
        self.step_by(amount)
        return "break"

    def _fullscreen_toggle_play(self):
        """Space toggles playback in fullscreen just like in the main window."""
        self.toggle_play()
        return "break"

    @staticmethod
    def _zoom_fullscreen(event,canvas,renderer,factor):
        widget=canvas.get_tk_widget(); ww=max(1,widget.winfo_width()); wh=max(1,widget.winfo_height())
        cw,ch=canvas.get_width_height(); px=event.x*cw/ww; py=(wh-event.y)*ch/wh
        for ax in renderer.axes:
            if ax.bbox.contains(px,py):
                xc,yc=ax.transData.inverted().transform((px,py)); x0,x1=ax.get_xlim(); y0,y1=ax.get_ylim()
                ax.set_xlim(xc+(x0-xc)*factor,xc+(x1-xc)*factor)
                ax.set_ylim(yc+(y0-yc)*factor,yc+(y1-yc)*factor)
            else:
                continue
        canvas.draw_idle(); return "break"

    def _update_fullscreen_views(self,state):
        alive=[]
        for item in self.fullscreen_views:
            try:
                if item["window"].winfo_exists():
                    item["renderer"].update(state); alive.append(item)
            except tk.TclError:
                pass
        self.fullscreen_views=alive

    def _on_slider(self,value):
        if not self.slider_guard and self.controller is not None:
            try:self.seek(int(float(value)))
            except Exception as exc:self.status_var.set(f"跳转失败：{exc}")
    def seek(self,index):
        if self.controller is None or self.reader is None or self.renderer is None:return
        self.pause()
        try:
            state=self.controller.seek(index);self.renderer.update(state);self._update_fullscreen_views(state);self.slider_guard=True;self.step_var.set(self.controller.current_index);self.slider_guard=False;self.step_text_var.set(self._step_description(state))
        except Exception as exc:self.slider_guard=False;messagebox.showerror("回放错误",str(exc),parent=self.root)
    def step_by(self,amount):
        if self.controller is not None:self.seek(self.controller.current_index+amount)
    def seek_end(self):
        if self.reader is not None:self.seek(self.reader.total_records-1)
    def toggle_play(self):
        if self.controller is None:return
        if self.playing:self.pause();return
        if self.controller.current_index>=self.reader.total_records-1:self.seek(0)
        self.playing=True;self.play_button.configure(text="暂停");self._play_tick()
    def _play_tick(self):
        if not self.playing or self.controller is None or self.reader is None:return
        idx=self.controller.current_index+1
        if idx>=self.reader.total_records:self.pause();return
        try:
            state=self.controller.seek(idx);self.renderer.update(state);self._update_fullscreen_views(state);self.slider_guard=True;self.step_var.set(self.controller.current_index);self.slider_guard=False;self.step_text_var.set(self._step_description(state));speed=float(self.speed_var.get().lower().replace("x",""));self.after_id=self.root.after(max(1,int(160/speed)),self._play_tick)
        except Exception as exc:self.pause();messagebox.showerror("回放错误",str(exc),parent=self.root)
    def pause(self):
        self.playing=False
        if self.after_id is not None:
            try:self.root.after_cancel(self.after_id)
            except tk.TclError:pass
            self.after_id=None
        if hasattr(self,"play_button"):self.play_button.configure(text="播放")
    def close(self):
        self.pause()
        if self.reader is not None:self.reader.close()
        for temp in self.temp_dirs:
            try:temp.cleanup()
            except Exception:pass
        self.root.destroy()


def run_app():
    # Enable per-monitor DPI awareness before creating the Tk window on Windows.
    try:
        import ctypes
        try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception: ctypes.windll.user32.SetProcessDPIAware()
    except Exception: pass
    root=tk.Tk()
    try:
        dpi=float(root.winfo_fpixels("1i")); root.tk.call("tk","scaling",dpi/72.0)
    except Exception: pass
    DualAgentViewerApp(root);root.mainloop()
