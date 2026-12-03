from pathlib import Path


REPLAY = Path(__file__).resolve().parents[1] / "dual_agent_viewer" / "replay_window.py"
RENDERER = Path(__file__).resolve().parents[1] / "dual_agent_viewer" / "renderer.py"


def test_replay_window_has_native_window_buttons_and_explicit_fullscreen():
    source = REPLAY.read_text(encoding="utf-8")
    assert "self.window.resizable(True, True)" in source
    assert "self.window.transient(parent)" not in source
    assert 'text="⛶ 全屏", command=self.toggle_window_fullscreen' in source
    assert 'self.window.bind("<Escape>"' in source
    assert 'self.window.attributes("-fullscreen", True)' in source


def test_replay_transport_is_directly_below_map_and_has_slider_play_speed():
    source = REPLAY.read_text(encoding="utf-8")
    assert "self.slider = tk.Scale(" in source
    assert "self.play_button = ttk.Button" in source
    assert "self.speed_box = ttk.Combobox" in source
    assert 'controls = ttk.LabelFrame(map_host, text="轨迹播放控制"' in source
    assert 'controls.pack(side="bottom", fill="x"' in source
    assert 'nav_host.pack(side="bottom", fill="x"' in source
    assert source.index("controls.pack(side=\"bottom\"") < source.index("self.canvas.get_tk_widget().pack(side=\"top\"")
    assert source.index("nav_host.pack(side=\"bottom\"") < source.index("self.canvas.get_tk_widget().pack(side=\"top\"")
    assert 'Figure(figsize=(15, 6.2), dpi=155' in source


def test_color_guide_is_on_demand_not_permanent():
    source = RENDERER.read_text(encoding="utf-8")
    assert "figure.legend" not in source
    assert "self._add_legend()" not in source
    replay = REPLAY.read_text(encoding="utf-8")
    assert 'text="颜色说明", command=self.show_color_guide' in replay
