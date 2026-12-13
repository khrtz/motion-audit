"""BVH reader (own parser, numpy only): forward kinematics to world joint positions and rotations."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..clip import Clip
from ..kinematics import FloatArray

_AXIS = {"X": 0, "Y": 1, "Z": 2}


@dataclass
class _Joint:
    name: str
    parent: int
    offset: FloatArray
    channels: list[str] = field(default_factory=list)
    first: int = 0


def _rot(axis: int, deg: FloatArray) -> FloatArray:
    t = np.radians(deg)
    c, s = np.cos(t), np.sin(t)
    m = np.zeros(t.shape + (3, 3))
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    m[..., axis, axis] = 1.0
    m[..., i, i] = c
    m[..., j, j] = c
    m[..., i, j] = -s
    m[..., j, i] = s
    return m


def parse(text: str) -> tuple[list[_Joint], FloatArray, float]:
    """Joints (with End Sites as joints named ``<parent>_End``), motion values (frames, channels)
    and the frame time."""
    tok = text.split()
    i = 0
    joints: list[_Joint] = []
    n_ch = 0

    def expect(word: str) -> None:
        nonlocal i
        if tok[i] != word:
            raise ValueError(f"BVH: expected {word!r} at token {i}, got {tok[i]!r}")
        i += 1

    def offset() -> FloatArray:
        nonlocal i
        expect("OFFSET")
        v = np.array([float(x) for x in tok[i:i + 3]])
        i += 3
        return v

    def node(parent: int) -> None:
        nonlocal i, n_ch
        kind = tok[i]
        i += 1
        if kind == "End":
            expect("Site")
            expect("{")
            off = offset()
            expect("}")
            joints.append(_Joint(joints[parent].name + "_End", parent, off))
            return
        name = tok[i]
        i += 1
        expect("{")
        idx = len(joints)
        joints.append(_Joint(name, parent, offset()))
        if tok[i] == "CHANNELS":
            k = int(tok[i + 1])
            joints[idx].channels = tok[i + 2:i + 2 + k]
            joints[idx].first = n_ch
            n_ch += k
            i += 2 + k
        while tok[i] != "}":
            if tok[i] not in ("JOINT", "End"):
                raise ValueError(f"BVH: unexpected token {tok[i]!r}")
            node(idx)
        i += 1

    expect("HIERARCHY")
    while tok[i] == "ROOT":
        node(-1)
    expect("MOTION")
    expect("Frames:")
    n_frames = int(tok[i])
    i += 1
    expect("Frame")
    expect("Time:")
    frame_time = float(tok[i])
    i += 1
    vals = np.array(tok[i:i + n_frames * n_ch], float)
    if vals.size != n_frames * n_ch:
        raise ValueError(f"BVH: expected {n_frames * n_ch} motion values, found {vals.size}")
    return joints, vals.reshape(n_frames, n_ch), frame_time


def forward_kinematics(joints: list[_Joint], motion: FloatArray) -> tuple[FloatArray, FloatArray]:
    """World positions (frames, joints, 3) and rotations (frames, joints, 3, 3)."""
    f = motion.shape[0]
    pos = np.zeros((f, len(joints), 3))
    rot = np.zeros((f, len(joints), 3, 3))
    for j, jt in enumerate(joints):
        local_t = np.broadcast_to(jt.offset, (f, 3)).copy()
        local_r = np.broadcast_to(np.eye(3), (f, 3, 3)).copy()
        pch = [(c, k) for k, c in enumerate(jt.channels) if c.endswith("position")]
        if pch:
            for c, k in pch:
                local_t[:, _AXIS[c[0]]] = motion[:, jt.first + k]
        for k, c in enumerate(jt.channels):
            if c.endswith("rotation"):
                local_r = local_r @ _rot(_AXIS[c[0]], motion[:, jt.first + k])
        if jt.parent < 0:
            pos[:, j] = local_t
            rot[:, j] = local_r
        else:
            pr = rot[:, jt.parent]
            pos[:, j] = pos[:, jt.parent] + np.einsum("fij,fj->fi", pr, local_t)
            rot[:, j] = pr @ local_r
    return pos, rot


def load_bvh(path: str | os.PathLike[str], *, scale: float | None = None, end_sites: bool = True,
             **clip_kw: Any) -> Clip:
    """Read a BVH file into a :class:`Clip` (Y up, as BVH files are).

    ``scale`` converts file units to metres; None guesses: a figure taller than 10 units in the
    first frame is taken to be in centimetres (x 0.01), otherwise metres. Pass it explicitly for
    other units. ``end_sites``: keep End Sites as joints (``<parent>_End``). Other keyword
    arguments go to :class:`Clip` (``skeleton``, ``loop``, ``root_velocity``, ...)."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        joints, motion, frame_time = parse(fh.read())
    pos, rot = forward_kinematics(joints, motion)
    keep = [k for k, jt in enumerate(joints) if end_sites or not jt.name.endswith("_End")]
    remap = {old: new for new, old in enumerate(keep)}
    parents = [remap.get(joints[k].parent, -1) for k in keep]
    pos, rot = pos[:, keep], rot[:, keep]
    if scale is None:
        h = pos[0, :, 1]
        scale = 0.01 if (h.max() - h.min()) > 10.0 else 1.0
    clip_kw.setdefault("name", os.path.splitext(os.path.basename(os.fspath(path)))[0])
    clip_kw.setdefault("up", "y")
    return Clip(pos * scale, [joints[k].name for k in keep], 1.0 / frame_time, rotations=rot,
                parents=parents, **clip_kw)
