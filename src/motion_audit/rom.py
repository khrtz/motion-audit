"""Range of motion as peak-to-peak rotation: the largest angle between any two samples of a
joint's parent-relative rotation. Use it to compare a reworked clip with the clip it came from
("does the whole body still take part?")."""
from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from .clip import Clip
from .kinematics import mat_to_quat


def peak_to_peak(clip: Clip, joints: Iterable[str] | None = None) -> dict[str, float]:
    """``{joint: degrees}``; parent-relative when ``clip.parents`` is known, else world rotation."""
    if clip.rotations is None:
        raise ValueError("peak_to_peak needs rotations")
    r = np.asarray(clip.rotations)
    names = list(joints) if joints is not None else list(clip.joint_names)
    out: dict[str, float] = {}
    for n in names:
        j = clip.index(n)
        rj = r[:, j]
        p = clip.parents[j] if clip.parents is not None else -1
        if p >= 0:
            rj = np.einsum("fji,fjk->fik", r[:, p], rj)          # parent^T @ child
        q = mat_to_quat(rj)
        d = np.clip(np.abs(q @ q.T), 0.0, 1.0)
        out[n] = float(np.degrees(2 * np.arccos(d.min())))
    return out


def compare(a: Clip, b: Clip, joints: Iterable[str] | None = None) -> dict[str, float]:
    """Peak-to-peak range of ``b`` over that of ``a`` per joint (1 = same range; 0.5 = half)."""
    ra, rb = peak_to_peak(a, joints), peak_to_peak(b, joints)
    return {k: (rb[k] / ra[k] if ra[k] > 1e-9 else float("nan")) for k in ra if k in rb}
