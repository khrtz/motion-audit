"""Small numeric helpers on sampled tracks (numpy only).

Positions are arrays ``(frames, 3)`` or ``(frames, joints, 3)``; rotations are ``(..., 3, 3)``
matrices. Angles are in degrees, lengths in metres, times in seconds.
"""
from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]


def deriv(x: ArrayLike, dt: float) -> FloatArray:
    """Central difference along axis 0 (one-sided at the ends)."""
    return np.gradient(np.asarray(x, float), dt, axis=0)


def steps(x: ArrayLike) -> FloatArray:
    """Forward differences along axis 0: ``x[i + 1] - x[i]`` (one fewer sample)."""
    xa = np.asarray(x, float)
    return xa[1:] - xa[:-1]


def rot_angle(ra: ArrayLike, rb: ArrayLike) -> FloatArray:
    """Angle (deg) of the rotation that takes ``ra`` to ``rb``, element-wise over leading axes."""
    m = np.einsum("...ij,...kj->...ik", np.asarray(rb, float), np.asarray(ra, float))
    c = (np.trace(m, axis1=-2, axis2=-1) - 1.0) / 2.0
    return np.degrees(np.arccos(np.clip(c, -1.0, 1.0)))


def mat_to_quat(r: ArrayLike) -> FloatArray:
    """Rotation matrices ``(..., 3, 3)`` to unit quaternions ``(..., 4)`` in (w, x, y, z) order."""
    m = np.asarray(r, float)
    shp = m.shape[:-2]
    m = m.reshape(-1, 3, 3)
    q = np.empty((len(m), 4))
    for i, a in enumerate(m):
        tr = a[0, 0] + a[1, 1] + a[2, 2]
        if tr > 0:
            s = np.sqrt(tr + 1.0) * 2
            q[i] = [0.25 * s, (a[2, 1] - a[1, 2]) / s, (a[0, 2] - a[2, 0]) / s, (a[1, 0] - a[0, 1]) / s]
        elif a[0, 0] > a[1, 1] and a[0, 0] > a[2, 2]:
            s = np.sqrt(1.0 + a[0, 0] - a[1, 1] - a[2, 2]) * 2
            q[i] = [(a[2, 1] - a[1, 2]) / s, 0.25 * s, (a[0, 1] + a[1, 0]) / s, (a[0, 2] + a[2, 0]) / s]
        elif a[1, 1] > a[2, 2]:
            s = np.sqrt(1.0 + a[1, 1] - a[0, 0] - a[2, 2]) * 2
            q[i] = [(a[0, 2] - a[2, 0]) / s, (a[0, 1] + a[1, 0]) / s, 0.25 * s, (a[1, 2] + a[2, 1]) / s]
        else:
            s = np.sqrt(1.0 + a[2, 2] - a[0, 0] - a[1, 1]) * 2
            q[i] = [(a[1, 0] - a[0, 1]) / s, (a[0, 2] + a[2, 0]) / s, (a[1, 2] + a[2, 1]) / s, 0.25 * s]
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    return q.reshape(shp + (4,))


def quat_to_mat(q: ArrayLike, order: str = "wxyz") -> FloatArray:
    """Unit quaternions ``(..., 4)`` to rotation matrices ``(..., 3, 3)``.

    ``order`` is ``"wxyz"`` (default) or ``"xyzw"`` (glTF's order)."""
    qa = np.asarray(q, float)
    if order == "xyzw":
        qa = qa[..., [3, 0, 1, 2]]
    elif order != "wxyz":
        raise ValueError(f"order must be 'wxyz' or 'xyzw', not {order!r}")
    qa = qa / np.linalg.norm(qa, axis=-1, keepdims=True)
    w, x, y, z = qa[..., 0], qa[..., 1], qa[..., 2], qa[..., 3]
    out = np.empty(qa.shape[:-1] + (3, 3))
    out[..., 0, 0] = 1 - 2 * (y * y + z * z)
    out[..., 0, 1] = 2 * (x * y - z * w)
    out[..., 0, 2] = 2 * (x * z + y * w)
    out[..., 1, 0] = 2 * (x * y + z * w)
    out[..., 1, 1] = 1 - 2 * (x * x + z * z)
    out[..., 1, 2] = 2 * (y * z - x * w)
    out[..., 2, 0] = 2 * (x * z - y * w)
    out[..., 2, 1] = 2 * (y * z + x * w)
    out[..., 2, 2] = 1 - 2 * (x * x + y * y)
    return out


def axis_angle(axis: ArrayLike, deg: float) -> FloatArray:
    """Rotation matrix of ``deg`` degrees about ``axis`` (right-handed)."""
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    t = np.radians(deg)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * k + (1 - np.cos(t)) * (k @ k)


def twist_angle(ra: ArrayLike, rb: ArrayLike, axis: ArrayLike) -> FloatArray:
    """Twist part (deg) of the rotation taking ``ra`` to ``rb`` about a world ``axis`` per sample.

    Swing-twist split: the delta rotation's quaternion is projected on the axis; what is left is
    the swing (the bone pointing somewhere else)."""
    d = np.einsum("...ij,...kj->...ik", np.asarray(rb, float), np.asarray(ra, float))
    q = mat_to_quat(d)
    ax = np.asarray(axis, float)
    ax = ax / np.maximum(np.linalg.norm(ax, axis=-1, keepdims=True), 1e-12)
    proj = np.sum(q[..., 1:] * ax, axis=-1)
    n = np.sqrt(q[..., 0] ** 2 + proj ** 2)
    w = np.where(n > 1e-12, np.abs(q[..., 0]) / np.maximum(n, 1e-12), 1.0)
    return np.degrees(2 * np.arccos(np.clip(w, -1.0, 1.0)))


def runs(mask: ArrayLike) -> list[tuple[int, int]]:
    """``[(start, end_inclusive)]`` of the True runs of a boolean sequence."""
    m = np.asarray(mask, bool)
    if m.size == 0:
        return []
    d = np.diff(np.concatenate([[0], m.astype(int), [0]]))
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1) - 1
    return list(zip(starts.tolist(), ends.tolist(), strict=True))


def unit(v: ArrayLike) -> FloatArray:
    va = np.asarray(v, float)
    return va / np.maximum(np.linalg.norm(va, axis=-1, keepdims=True), 1e-12)
