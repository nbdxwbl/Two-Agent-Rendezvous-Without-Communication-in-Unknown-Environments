"""Small registry for curated benchmark maps with safe in-process caching."""
from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from pathlib import Path
import threading
from typing import Any

import numpy as np

from maps.grid_map import GridMap
from maps.map_loader import load_movingai_map


class MapRegistry:
    """Metadata registry and bounded parsed-map cache.

    ``load`` keeps its historical copy-on-return behavior by default. Batch
    runners may request ``copy=False`` to reuse a shared read-only map; this
    avoids rereading, reparsing, and recopying the same static benchmark map.
    Cached entries are invalidated when the file's device/inode/size/mtime or
    ctime changes. A requested checksum is verified before a cache entry is
    first accepted or whenever its file signature changes. The LRU cache is
    bounded to avoid retaining every large map during a long multi-map batch.
    """

    MAX_CACHED_MAPS = 4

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
        self._cache: OrderedDict[
            str, tuple[tuple[int, int, int, int, int], str | None, GridMap]
        ] = OrderedDict()
        self._cache_lock = threading.RLock()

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

    @staticmethod
    def _file_signature(path: Path) -> tuple[int, int, int, int, int]:
        stat = path.stat()
        return (
            int(getattr(stat, "st_dev", 0)),
            int(getattr(stat, "st_ino", 0)),
            int(stat.st_size),
            int(stat.st_mtime_ns),
            int(stat.st_ctime_ns),
        )

    def load(
        self,
        map_id: str,
        *,
        verify_hash: bool = True,
        copy: bool = True,
    ) -> GridMap:
        """Load a map, optionally returning the shared read-only cached object.

        ``copy=True`` is the backward-compatible default: each call returns an
        independent writable GridMap. ``copy=False`` returns the same cached
        GridMap instance, whose grid is marked read-only.
        """
        if not isinstance(copy, bool):
            raise TypeError("copy must be a bool.")
        item = self.get(map_id)
        path = (self.root / item["path"]).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError(f"Map path escapes registry root: {item['path']}")

        expected_hash = item.get("map_sha256") if verify_hash else None
        with self._cache_lock:
            # A writer may replace a map while it is being hashed/parsed. Retry
            # once if the filesystem signature changes during this operation.
            for attempt in range(2):
                signature = self._file_signature(path)
                cached = self._cache.get(map_id)
                if cached is not None and cached[0] == signature:
                    actual_hash, cached_map = cached[1], cached[2]
                    if expected_hash and actual_hash is None:
                        actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
                    if expected_hash and actual_hash != expected_hash:
                        raise ValueError(f"Map checksum mismatch for {map_id}: file content changed.")
                    if self._file_signature(path) == signature:
                        self._cache[map_id] = (signature, actual_hash, cached_map)
                        self._cache.move_to_end(map_id)
                        grid_map = cached_map
                        break
                    continue

                actual_hash = None
                if expected_hash:
                    actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
                    if actual_hash != expected_hash:
                        raise ValueError(f"Map checksum mismatch for {map_id}: file content changed.")
                parsed_map = load_movingai_map(path)
                expected = (int(item["width"]), int(item["height"]))
                if (parsed_map.width, parsed_map.height) != expected:
                    raise ValueError(
                        f"Registry dimension mismatch for {map_id}: expected {expected}, "
                        f"got {(parsed_map.width, parsed_map.height)}"
                    )
                # Back the shared array with immutable bytes. Unlike merely
                # clearing NumPy's WRITEABLE flag on an owning array, callers
                # cannot re-enable writes and invalidate cached derived data.
                immutable_bytes = parsed_map.grid.tobytes(order="C")
                parsed_map.grid = np.frombuffer(immutable_bytes, dtype=np.uint8).reshape(
                    parsed_map.height, parsed_map.width
                )
                if self._file_signature(path) != signature:
                    continue
                self._cache[map_id] = (signature, actual_hash, parsed_map)
                self._cache.move_to_end(map_id)
                while len(self._cache) > self.MAX_CACHED_MAPS:
                    self._cache.popitem(last=False)
                grid_map = parsed_map
                break
            else:
                raise RuntimeError(f"Map file changed repeatedly while loading: {path}")

        if not copy:
            return grid_map
        return GridMap(
            grid=grid_map.grid,
            metadata=grid_map.metadata,
            source_path=grid_map.source_path,
        )
