"""Condition-aware storage for generated maps (no sequential map numbers)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any

from maps.grid_map import GridMap
from maps.map_loader import save_movingai_map


def _safe_name(value: str) -> str:
    value = re.sub(r"[^\w.-]+", "-", str(value).strip(), flags=re.UNICODE)
    value = re.sub(r"-+", "-", value).strip("-.")
    return (value or "generated-map")[:64]


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def map_fingerprint(grid_map: GridMap) -> str:
    header = f"{grid_map.width}x{grid_map.height}:".encode("ascii")
    return hashlib.sha256(header + grid_map.grid.tobytes(order="C")).hexdigest()


def save_generated_map(
    grid_map: GridMap,
    root_directory: str | Path,
    *,
    map_name: str,
    generation_conditions: dict[str, Any],
) -> tuple[Path, str]:
    """Save by generation-condition hash; identical conditions reuse one path.

    The generated map and its metadata sidecar are replaced when the same
    condition key is generated again. Different conditions receive a distinct
    deterministic filename, even when ``map_name`` is the same.
    """
    root = Path(root_directory)
    name = _safe_name(map_name)
    condition_hash = hashlib.sha256(_canonical(generation_conditions).encode("utf-8")).hexdigest()
    map_id = f"{name}_{condition_hash[:12]}"
    map_path = root / f"{map_id}.map"
    metadata_path = root / f"{map_id}.json"
    payload = {
        "map_id": map_id,
        "map_name": name,
        "generation_conditions": generation_conditions,
        "map_fingerprint": map_fingerprint(grid_map),
        "width": grid_map.width,
        "height": grid_map.height,
        "free_cell_count": grid_map.free_cell_count,
        "blocked_cell_count": grid_map.blocked_cell_count,
    }
    root.mkdir(parents=True, exist_ok=True)
    # The deterministic key makes this the same map condition. Rewriting both
    # files removes stale data if the generator implementation has changed.
    save_movingai_map(grid_map, map_path)
    temporary = metadata_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(metadata_path)
    return map_path, map_id
