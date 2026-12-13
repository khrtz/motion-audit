"""``audit(clip) -> Report``: run every check on one clip."""
from __future__ import annotations

from collections.abc import Callable, Iterable

from . import checks as C
from .clip import Clip
from .report import Check, Report
from .thresholds import DEFAULT, Thresholds

CheckFn = Callable[[Clip, Thresholds], list[Check]]

#: Check groups in report order. Names of the checks each group produces are in docs/thresholds.md.
GROUPS: dict[str, CheckFn] = {
    "foot_slide": C.foot_slide,
    "foot_speed_ratio": C.foot_speed_ratio,
    "slide_causes": C.slide_causes,
    "loop_seam": C.loop_seam,
    "floor_penetration": C.floor_penetration,
    "knee_direction": C.knee_direction,
    "twist_flip": C.twist_flip,
    "joint_rom": C.joint_rom,
}


def audit(clip: Clip, thresholds: Thresholds = DEFAULT, *, expected_speed: float | None = None,
          only: Iterable[str] | None = None) -> Report:
    """Audit one clip.

    Args:
        clip: the clip.
        thresholds: limits; ``dataclasses.replace(DEFAULT, contact_height_m=0.02)`` to change one.
        expected_speed: the speed (m/s) the game moves the character at while this clip plays;
            enables the ``speed_match`` gate.
        only: run only these groups (keys of :data:`GROUPS`, plus ``"stance_speed"``).
    """
    want = set(only) if only is not None else None
    rep = Report(clip.name)
    for name, fn in GROUPS.items():
        if want is None or name in want:
            rep.checks += fn(clip, thresholds)
        if name == "slide_causes" and (want is None or "stance_speed" in want):
            rep.checks += C.stance_speed(clip, thresholds, expected_speed)
    return rep
