"""glTF 2.0 / GLB animation reader (numpy only): samples one animation at a fixed rate and runs
forward kinematics over the node tree to world joint positions and rotations."""
from __future__ import annotations

import base64
import json
import os
import struct
from typing import Any

import numpy as np

from ..clip import Clip
from ..kinematics import FloatArray, quat_to_mat

_COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _read(path: str) -> tuple[dict[str, Any], list[bytes]]:
    with open(path, "rb") as fh:
        raw = fh.read()
    base = os.path.dirname(path)
    bin_chunk = b""
    if raw[:4] == b"glTF":
        off = 12
        doc: dict[str, Any] = {}
        while off < len(raw):
            length, kind = struct.unpack_from("<II", raw, off)
            data = raw[off + 8:off + 8 + length]
            if kind == 0x4E4F534A:
                doc = json.loads(data)
            elif kind == 0x004E4942:
                bin_chunk = data
            off += 8 + length
    else:
        doc = json.loads(raw.decode("utf-8"))
    buffers = []
    for b in doc.get("buffers", []):
        uri = b.get("uri")
        if uri is None:
            buffers.append(bin_chunk)
        elif uri.startswith("data:"):
            buffers.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            with open(os.path.join(base, uri), "rb") as fh:
                buffers.append(fh.read())
    return doc, buffers


def _accessor(doc: dict[str, Any], buffers: list[bytes], k: int) -> FloatArray:
    acc = doc["accessors"][k]
    if "sparse" in acc:
        raise NotImplementedError("sparse accessors are not supported")
    dtype = np.dtype(_COMP[acc["componentType"]])
    nc = _NCOMP[acc["type"]]
    count = acc["count"]
    if "bufferView" not in acc:
        return np.zeros((count, nc))
    bv = doc["bufferViews"][acc["bufferView"]]
    data = buffers[bv["buffer"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride") or dtype.itemsize * nc
    arr = np.ndarray((count, nc), dtype=dtype, buffer=data, offset=start, strides=(stride, dtype.itemsize))
    out = arr.astype(float)
    if acc.get("normalized") and dtype.kind in "iu":
        out = np.maximum(out / float(np.iinfo(dtype.name).max), -1.0)
    return out


def _slerp(a: FloatArray, b: FloatArray, u: FloatArray) -> FloatArray:
    d = np.sum(a * b, axis=-1, keepdims=True)
    b = np.where(d < 0, -b, b)
    d = np.abs(d)
    th = np.arccos(np.clip(d, -1.0, 1.0))
    s = np.sin(th)
    small = s < 1e-6
    w0 = np.where(small, 1 - u, np.sin((1 - u) * th) / np.where(small, 1, s))
    w1 = np.where(small, u, np.sin(u * th) / np.where(small, 1, s))
    q = w0 * a + w1 * b
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def _sample(times: FloatArray, values: FloatArray, interp: str, t: FloatArray, is_rot: bool) -> FloatArray:
    n = len(times)
    if interp == "CUBICSPLINE":
        values = values.reshape(n, 3, -1)
        tan_in, v, tan_out = values[:, 0], values[:, 1], values[:, 2]
    else:
        v = values
    if n == 1:
        return np.repeat(v[:1], len(t), axis=0)
    k = np.clip(np.searchsorted(times, t, side="right") - 1, 0, n - 2)
    t0, t1 = times[k], times[k + 1]
    td = np.maximum(t1 - t0, 1e-12)
    u = np.clip((t - t0) / td, 0.0, 1.0)[:, None]
    if interp == "STEP":
        out = np.where(u >= 1.0, v[k + 1], v[k])
    elif interp == "CUBICSPLINE":
        u2, u3 = u * u, u * u * u
        out = ((2 * u3 - 3 * u2 + 1) * v[k] + (u3 - 2 * u2 + u) * td[:, None] * tan_out[k]
               + (-2 * u3 + 3 * u2) * v[k + 1] + (u3 - u2) * td[:, None] * tan_in[k + 1])
        if is_rot:
            out = out / np.linalg.norm(out, axis=-1, keepdims=True)
    elif is_rot:
        out = _slerp(v[k], v[k + 1], u)
    else:
        out = (1 - u) * v[k] + u * v[k + 1]
    return out


def animation_names(path: str | os.PathLike[str]) -> list[str]:
    doc, _ = _read(os.fspath(path))
    return [a.get("name", f"animation_{i}") for i, a in enumerate(doc.get("animations", []))]


def load_gltf(path: str | os.PathLike[str], animation: str | int = 0, *, fps: float = 30.0, skin: int = 0,
              **clip_kw: Any) -> Clip:
    """Read one animation of a ``.gltf`` / ``.glb`` into a :class:`Clip` (Y up, metres).

    The joints are the joints of skin ``skin`` (all animated nodes when the file has no skin).
    The animation is sampled every ``1 / fps`` seconds from 0 to its last key, the last key
    included. Other keyword arguments go to :class:`Clip`."""
    path = os.fspath(path)
    doc, buffers = _read(path)
    anims = doc.get("animations", [])
    if not anims:
        raise ValueError(f"{path}: no animations")
    if isinstance(animation, str):
        names = [a.get("name", "") for a in anims]
        if animation not in names:
            raise KeyError(f"no animation {animation!r}; have {names}")
        anim = anims[names.index(animation)]
    else:
        anim = anims[animation]
    nodes = doc["nodes"]
    parent = [-1] * len(nodes)
    for i, nd in enumerate(nodes):
        for c in nd.get("children", []):
            parent[c] = i

    end = 0.0
    for s in anim["samplers"]:
        end = max(end, float(doc["accessors"][s["input"]]["max"][0]))
    n = int(np.floor(end * fps + 1e-6)) + 1
    t = np.arange(n) / fps
    if t[-1] < end - 1e-6:
        t = np.append(t, end)

    # rest TRS per node, broadcast over time, then overwritten by channels
    T = np.zeros((len(nodes), len(t), 3))
    Q = np.zeros((len(nodes), len(t), 4))
    S = np.ones((len(nodes), len(t), 3))
    M: list[FloatArray | None] = [None] * len(nodes)
    for i, nd in enumerate(nodes):
        if "matrix" in nd:
            M[i] = np.array(nd["matrix"], float).reshape(4, 4).T
        T[i] = nd.get("translation", [0, 0, 0])
        Q[i] = nd.get("rotation", [0, 0, 0, 1])
        S[i] = nd.get("scale", [1, 1, 1])
    animated = set()
    for ch in anim["channels"]:
        tgt = ch["target"]
        if "node" not in tgt or tgt["path"] not in ("translation", "rotation", "scale"):
            continue
        smp = anim["samplers"][ch["sampler"]]
        times = _accessor(doc, buffers, smp["input"])[:, 0]
        vals = _accessor(doc, buffers, smp["output"])
        out = _sample(times, vals, smp.get("interpolation", "LINEAR"), t, tgt["path"] == "rotation")
        nd = tgt["node"]
        M[nd] = None
        animated.add(nd)
        {"translation": T, "rotation": Q, "scale": S}[tgt["path"]][nd] = out

    world: dict[int, FloatArray] = {}

    def world_of(i: int) -> FloatArray:
        if i in world:
            return world[i]
        m = np.zeros((len(t), 4, 4))
        if M[i] is not None:
            m[:] = M[i]
        else:
            m[:, :3, :3] = quat_to_mat(Q[i], order="xyzw") * S[i][:, None, :]
            m[:, :3, 3] = T[i]
            m[:, 3, 3] = 1.0
        if parent[i] >= 0:
            m = world_of(parent[i]) @ m
        world[i] = m
        return m

    skins = doc.get("skins", [])
    joints = list(skins[skin]["joints"]) if skins else sorted(animated)
    mats = np.stack([world_of(j) for j in joints], axis=1)           # (frames, joints, 4, 4)
    pos = mats[..., :3, 3]
    lin = mats[..., :3, :3]
    rot = lin / np.maximum(np.linalg.norm(lin, axis=-2, keepdims=True), 1e-12)
    jset = {j: k for k, j in enumerate(joints)}

    def jparent(j: int) -> int:
        p = parent[j]
        while p >= 0 and p not in jset:
            p = parent[p]
        return jset.get(p, -1)

    names = [nodes[j].get("name", f"node_{j}") for j in joints]
    clip_kw.setdefault("name", anim.get("name", os.path.splitext(os.path.basename(path))[0]))
    clip_kw.setdefault("up", "y")
    return Clip(pos, names, fps, rotations=rot, parents=[jparent(j) for j in joints], **clip_kw)
