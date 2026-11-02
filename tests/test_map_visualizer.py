from maps.map_generator import generate_empty_map
from visualization.map_visualizer import save_map_preview


def test_visualizer_saves_png_without_interactive_backend(tmp_path):
    grid_map = generate_empty_map(4, 3)
    output_path = save_map_preview(
        grid_map,
        tmp_path / "preview.png",
        positions={"A": (0, 0), "B": (3, 2)},
    )

    assert output_path.is_file()
    assert output_path.stat().st_size > 0
