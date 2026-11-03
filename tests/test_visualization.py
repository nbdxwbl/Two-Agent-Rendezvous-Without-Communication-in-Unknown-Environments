from maps.map_generator import generate_empty_map
from simulation.records import Action
from simulation.simulator import Simulator
from visualization.trajectory_visualizer import save_simulation_gif


class FixedPolicy:
    def __init__(self, action):
        self.action = action

    def reset(self, seed=None):
        return None

    def select_action(self, observation):
        return self.action


def test_saved_history_can_be_exported_to_gif(tmp_path):
    grid_map = generate_empty_map(5, 3)
    simulator = Simulator(
        grid_map,
        (1, 1),
        (3, 1),
        FixedPolicy(Action.RIGHT),
        FixedPolicy(Action.LEFT),
        max_steps=5,
    )
    simulator.run()

    output = save_simulation_gif(
        grid_map, simulator.step_records, tmp_path / "history.gif", fps=2
    )

    assert output.is_file()
    assert output.stat().st_size > 0


def test_exploration_regions_use_distinct_tints_and_routes_have_outlines():
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import to_hex

    from simulation.records import CellState
    from visualization.trajectory_visualizer import _draw_map_axes

    grid_map = generate_empty_map(3, 2)
    figure = Figure(figsize=(4, 3))
    FigureCanvasAgg(figure)
    axes = figure.subplots()

    _draw_map_axes(
        axes,
        grid_map,
        title="Ground truth",
        known=None,
        known_a={(0, 0): CellState.FREE, (1, 0): CellState.FREE},
        known_b={(1, 0): CellState.FREE, (2, 0): CellState.FREE},
        panel_agent=None,
        trajectory_a=[(0, 0), (1, 0)],
        trajectory_b=[(2, 0), (1, 0)],
        position_a=(1, 0),
        position_b=(1, 0),
        step=1,
        status="SUCCESS_SAME_CELL",
    )

    patch_colors = {to_hex(patch.get_facecolor()) for patch in axes.patches}
    assert "#fce4e4" in patch_colors  # Agent A explored area
    assert "#e1eeff" in patch_colors  # Agent B explored area
    assert "#e9d5ff" in patch_colors  # Shared explored area

    line_colors = [line.get_color() for line in axes.lines]
    assert line_colors.count("#202733") == 2  # Dark route underlays
    assert "#D9485F" in line_colors
    assert "#1677C8" in line_colors


def test_gif_export_uses_agg_without_pyplot_window(tmp_path, monkeypatch):
    import matplotlib.pyplot as plt

    def fail_if_gui_figure_is_created(*args, **kwargs):
        raise AssertionError("GIF export must not create a pyplot/Tk window")

    monkeypatch.setattr(plt, "subplots", fail_if_gui_figure_is_created)
    grid_map = generate_empty_map(5, 3)
    simulator = Simulator(
        grid_map,
        (1, 1),
        (3, 1),
        FixedPolicy(Action.RIGHT),
        FixedPolicy(Action.LEFT),
        max_steps="2n",
    )
    simulator.run()
    output = save_simulation_gif(
        grid_map, simulator.step_records, tmp_path / "agg_history.gif", fps=2
    )
    assert output.is_file()
    assert output.stat().st_size > 0
