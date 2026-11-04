"""Small, explicit registry for curated benchmark maps.

The registry is metadata only. It does not change map loading or simulation APIs.
"""
from __future__ import annotations

import json
import hashlib
from pathlib import Path
from typing import Any

from maps.map_loader import load_movingai_map


class MapRegistry:
    def __init__(self, registry_path: str | Path | None = None) -> None:
        self.path = Path(registry_path) if registry_path else Path(__file__).with_name("map_registry.json")
        if not self.path.is_file():
            raise FileNotFoundError(f"Map registry not found: {self.path}")
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.root = self.path.parent
        entries = payload.get("maps")
        if not isinstance(entries, list):
            raise ValueError("map_registry.json must contain a 'maps' list.")
        self.metadata: dict[str, Any] = payload
        self._maps: dict[str, dict[str, Any]] = {}
        for item in entries:
            map_id = item.get("map_id")
            if not map_id or map_id in self._maps:
                raise ValueError(f"Missing or duplicate map_id in registry: {map_id!r}")
            self._maps[map_id] = item

    def list_maps(
        self,
        *,
        active_only: bool = True,
        category: str | None = None,
        size: int | None = None,
    ) -> list[dict[str, Any]]:
        result = []
        for item in self._maps.values():
            if active_only and not item.get("active", False):
                continue
            if category and item.get("category") != category:
                continue
            if size and (item.get("width") != size or item.get("height") != size):
                continue
            result.append(dict(item))
        return result

    def get(self, map_id: str) -> dict[str, Any]:
        try:
            return dict(self._maps[map_id])
        except KeyError as exc:
            raise KeyError(f"Unknown map_id: {map_id}") from exc

    def load(self, map_id: str, *, verify_hash: bool = True):
        item = self.get(map_id)
        path = (self.root / item["path"]).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError(f"Map path escapes registry root: {item['path']}")
        if verify_hash and item.get("map_sha256"):
            actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            if actual_hash != item["map_sha256"]:
                raise ValueError(f"Map checksum mismatch for {map_id}: file content changed.")
        grid_map = load_movingai_map(path)
        expected = (int(item["width"]), int(item["height"]))
        if (grid_map.width, grid_map.height) != expected:
            raise ValueError(
                f"Registry dimension mismatch for {map_id}: expected {expected}, "
                f"got {(grid_map.width, grid_map.height)}"
            )
        return grid_map
