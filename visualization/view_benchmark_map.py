from pathlib import Path

# Fix PyCharm and Matplotlib backend compatibility
import matplotlib
matplotlib.use("TkAgg", force=True)

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch



# ============================================================
# 1. Map file configuration
# ============================================================

from pathlib import Path

MAP_PATH = Path(
    r"C:\Users\21763\Desktop\毕业设计\Graduation_Design_Code_Practice\maps\benchmarks\simple_test_maps\maps\02_rendezvous\cross_intersection_w7_h7.map"
)


# ============================================================
# 2. Read Moving AI map
# ============================================================

def load_movingai_map(file_path):
    """Read an ASCII grid map in Moving AI format."""

    if not file_path.exists():
        raise FileNotFoundError(
            f"Map file not found: {file_path}\n"
            "Please check MAP_PATH and the map filename."
        )

    lines = file_path.read_text(
        encoding="utf-8-sig"
    ).splitlines()

    header = {}

    map_index = None

    for index, line in enumerate(lines):
        if line.strip().lower() == "map":
            map_index = index
            break

        parts = line.split(maxsplit=1)

        if len(parts) == 2:
            header[parts[0].lower()] = parts[1]

    if map_index is None:
        raise ValueError("Invalid map file: missing map header.")

    height = int(header["height"])
    width = int(header["width"])

    rows = lines[map_index + 1:map_index + 1 + height]

    if len(rows) != height:
        raise ValueError("Map height does not match header.")

    for row_index, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"Invalid row {row_index}: "
                f"expected {width}, got {len(row)}."
            )

    return rows, width, height


# ============================================================
# 3. Convert map characters into display values
# ============================================================

SYMBOLS = {
    ".": 0,
    "G": 0,
    "@": 1,
    "O": 1,
    "T": 1,
    "S": 2,
    "W": 3,
}


def convert_to_grid(rows):
    """Convert ASCII map rows into a numeric grid."""

    unknown = {
        char
        for row in rows
        for char in row
        if char not in SYMBOLS
    }

    if unknown:
        raise ValueError(
            f"Unsupported map symbols: {unknown}"
        )

    return np.array([
        [SYMBOLS[char] for char in row]
        for row in rows
    ])


# ============================================================
# 4. Visualize map
# ============================================================

def visualize_map(file_path):

    rows, width, height = load_movingai_map(file_path)

    grid = convert_to_grid(rows)

    cmap = ListedColormap([
        "#F4F4F4",  # Passable
        "#292929",  # Blocked
        "#D6A64B",  # Swamp
        "#4B91C6",  # Water
    ])

    norm = BoundaryNorm(
        [-0.5, 0.5, 1.5, 2.5, 3.5],
        cmap.N
    )

    fig, ax = plt.subplots(figsize=(10, 8))

    ax.imshow(
        grid,
        cmap=cmap,
        norm=norm,
        interpolation="nearest",
        origin="upper"
    )

    ax.set_title(
        f"{file_path.name} | {width} x {height}",
        fontsize=13
    )

    ax.set_xlabel("X Coordinate")
    ax.set_ylabel("Y Coordinate")

    legend_items = [
        Patch(facecolor="#F4F4F4", edgecolor="gray",
              label="Passable"),
        Patch(facecolor="#292929", label="Blocked"),
        Patch(facecolor="#D6A64B", label="Swamp"),
        Patch(facecolor="#4B91C6", label="Water"),
    ]

    ax.legend(
        handles=legend_items,
        loc="upper right",
        bbox_to_anchor=(1.18, 1)
    )

    ax.set_aspect("equal")
    plt.tight_layout()
    plt.show()


# ============================================================
# 5. Main
# ============================================================

if __name__ == "__main__":
    visualize_map(MAP_PATH)
