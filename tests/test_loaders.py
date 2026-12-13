from __future__ import annotations

import base64
import json
import struct
from pathlib import Path

import numpy as np
import pytest
from conftest import write_flat_bvh

from motion_audit import audit, load, load_bvh, load_gltf, synthetic
from motion_audit.loaders import animation_names

CHAIN_BVH = """HIERARCHY
ROOT Hips
{
  OFFSET 0 0 0
  CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation
  JOINT Knee
  {
    OFFSET 0 -1 0
    CHANNELS 3 Zrotation Xrotation Yrotation
    End Site
    {
      OFFSET 0 -1 0
    }
  }
}
MOTION
Frames: 3
Frame Time: 0.5
0 2 0 0 0 0 0 0 0
1 2 0 90 0 0 0 0 90
1 2 0 90 0 0 0 0 90
"""


def test_bvh_forward_kinematics(tmp_path: Path) -> None:
    f = tmp_path / "chain.bvh"
    f.write_text(CHAIN_BVH)
    c = load_bvh(f, scale=1.0, skeleton="roles")
    assert c.fps == 2.0
    assert c.joint_names == ["Hips", "Knee", "Knee_End"]
    assert c.parents == [-1, 0, 1]
    p = np.asarray(c.positions)
    np.testing.assert_allclose(p[0], [[0, 2, 0], [0, 1, 0], [0, 0, 0]], atol=1e-12)
    # frame 1: hips at x=1 turned 90 deg about Z, so its -Y child offset points to +X
    np.testing.assert_allclose(p[1, 1], [2, 2, 0], atol=1e-12)
    # the knee's own 90 deg about Y does not move a point on its Y axis
    np.testing.assert_allclose(p[1, 2], [3, 2, 0], atol=1e-12)
    assert c.rotations is not None
    np.testing.assert_allclose(np.linalg.det(np.asarray(c.rotations)), 1.0)
    assert load_bvh(f, scale=1.0, end_sites=False).joint_names == ["Hips", "Knee"]


def test_bvh_round_trip_keeps_the_audit(tmp_path: Path) -> None:
    clip = synthetic.walk(slide=0.3)
    f = tmp_path / "walk.bvh"
    write_flat_bvh(clip, str(f), unit=100.0)
    back = load(f, loop=True, end_sites=False, ground_offset=synthetic.GROUND_OFFSET)   # cm guessed
    np.testing.assert_allclose(back.positions, clip.positions, atol=1e-6)
    assert back.roles == clip.roles
    a, b = audit(clip), audit(back)
    for name in ("foot_slide_moving", "foot_speed_ratio", "loop_seam", "knee_reversal"):
        assert a[name].passed == b[name].passed
        assert a[name].value == pytest.approx(b[name].value, rel=1e-4, abs=1e-6)


def _gltf_doc(times: np.ndarray, quats: np.ndarray, trans: np.ndarray) -> tuple[dict, bytes]:
    blob = times.astype("<f4").tobytes() + quats.astype("<f4").tobytes() + trans.astype("<f4").tobytes()
    n = len(times)
    doc = {
        "asset": {"version": "2.0"},
        "nodes": [{"name": "Armature", "children": [1], "translation": [0, 0, 1]},
                  {"name": "Hips", "children": [2], "translation": [0, 1, 0]},
                  {"name": "Knee", "translation": [0, -0.5, 0]}],
        "skins": [{"joints": [1, 2]}],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 4 * n},
                        {"buffer": 0, "byteOffset": 4 * n, "byteLength": 16 * n},
                        {"buffer": 0, "byteOffset": 20 * n, "byteLength": 12 * n}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": n, "type": "SCALAR",
                       "min": [float(times.min())], "max": [float(times.max())]},
                      {"bufferView": 1, "componentType": 5126, "count": n, "type": "VEC4"},
                      {"bufferView": 2, "componentType": 5126, "count": n, "type": "VEC3"}],
        "animations": [{"name": "Turn", "samplers": [{"input": 0, "output": 1, "interpolation": "LINEAR"},
                                                     {"input": 0, "output": 2, "interpolation": "STEP"}],
                        "channels": [{"sampler": 0, "target": {"node": 1, "path": "rotation"}},
                                     {"sampler": 1, "target": {"node": 1, "path": "translation"}}]}],
    }
    return doc, blob


def _quat_z(deg: float) -> list[float]:
    h = np.radians(deg) / 2
    return [0.0, 0.0, float(np.sin(h)), float(np.cos(h))]      # x, y, z, w


@pytest.mark.parametrize("kind", ["gltf", "glb"])
def test_gltf_sampling_and_fk(tmp_path: Path, kind: str) -> None:
    times = np.array([0.0, 1.0])
    quats = np.array([_quat_z(0), _quat_z(90)])
    trans = np.array([[0, 1, 0], [5, 1, 0]])
    doc, blob = _gltf_doc(times, quats, trans)
    if kind == "gltf":
        doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(blob).decode()
        f = tmp_path / "a.gltf"
        f.write_text(json.dumps(doc))
    else:
        js = json.dumps(doc).encode()
        js += b" " * (-len(js) % 4)
        blob += b"\0" * (-len(blob) % 4)
        body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + blob
        f = tmp_path / "a.glb"
        f.write_bytes(b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body)
    assert animation_names(f) == ["Turn"]
    c = load_gltf(f, "Turn", fps=4, skeleton="roles")
    assert c.n_frames == 5 and c.duration == pytest.approx(1.0)
    assert c.joint_names == ["Hips", "Knee"] and c.parents == [-1, 0]
    p = np.asarray(c.positions)
    np.testing.assert_allclose(p[0], [[0, 1, 1], [0, 0.5, 1]], atol=1e-6)
    # halfway: slerp gives 45 deg about Z; STEP translation still the first key
    s = np.sqrt(0.5) * 0.5
    np.testing.assert_allclose(p[2, 1], [s, 1 - s, 1], atol=1e-6)
    np.testing.assert_allclose(p[4], [[5, 1, 1], [5.5, 1, 1]], atol=1e-6)
    assert load(f, fps=4).n_frames == 5


def test_unknown_extension(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        load(tmp_path / "x.fbx")
