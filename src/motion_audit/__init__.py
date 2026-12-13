"""motion-audit: numeric quality checks for character animation clips (numpy only)."""
from __future__ import annotations

from .audit import GROUPS, audit
from .clip import Clip
from .loaders import load, load_bvh, load_gltf
from .report import Check, Report
from .skeletons import MIXAMO, ROLES, SKELETONS, UAL
from .thresholds import DEFAULT, Thresholds
from .variants import check_variant

__version__ = "0.1.0"

__all__ = [
    "Check", "Clip", "DEFAULT", "GROUPS", "MIXAMO", "ROLES", "Report", "SKELETONS", "Thresholds", "UAL",
    "audit", "check_variant", "load", "load_bvh", "load_gltf", "__version__",
]
