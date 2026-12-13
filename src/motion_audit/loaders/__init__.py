"""File readers. Both are numpy-only."""
from __future__ import annotations

import os
from typing import Any

from ..clip import Clip
from .bvh import load_bvh
from .gltf import animation_names, load_gltf


def load(path: str | os.PathLike[str], **kw: Any) -> Clip:
    """Read a ``.bvh``, ``.gltf`` or ``.glb`` file (dispatch on the extension)."""
    ext = os.path.splitext(os.fspath(path))[1].lower()
    if ext == ".bvh":
        return load_bvh(path, **kw)
    if ext in (".gltf", ".glb"):
        return load_gltf(path, **kw)
    raise ValueError(f"unsupported file type {ext!r} (bvh, gltf, glb)")


__all__ = ["animation_names", "load", "load_bvh", "load_gltf"]
