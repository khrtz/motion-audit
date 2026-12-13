"""Skeleton naming, variants, range of motion, helpers, CLI."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from conftest import write_flat_bvh

from motion_audit import Clip, check_variant, rom, synthetic
from motion_audit.cli import main
from motion_audit.kinematics import axis_angle, mat_to_quat, quat_to_mat, rot_angle, runs, twist_angle
from motion_audit.skeletons import MIXAMO, normalize_name, resolve


def test_mixamo_prefixes_and_auto() -> None:
    names = ["mixamorig:" + n for n in MIXAMO.values()]
    roles = resolve(names)
    assert roles["knee_l"] == "mixamorig:LeftLeg" and roles["toe_r"] == "mixamorig:RightToeBase"
    assert normalize_name("mixamorig1_LeftFoot") == "leftfoot"
    assert normalize_name("Armature|thigh_l") == "thigh_l"
    assert resolve(synthetic.JOINTS)["hips"] == "pelvis"
    assert resolve(synthetic.JOINTS, "mixamo") == {}


def test_custom_mapping() -> None:
    m = {"hips": "root", "ankle_l": "LAnk"}
    assert resolve(["root", "LAnk"], m) == m
    with pytest.raises(KeyError):
        resolve(["root"], m)
    with pytest.raises(KeyError):
        resolve(["root"], {"heel": "root"})
    with pytest.raises(KeyError):
        resolve(["root"], "unknown-rig")


def test_clip_validation() -> None:
    with pytest.raises(ValueError):
        Clip(np.zeros((5, 2)), ["a", "b"], 30)
    with pytest.raises(ValueError):
        Clip(np.zeros((5, 2, 3)), ["a"], 30)
    with pytest.raises(ValueError):
        Clip(np.zeros((5, 1, 3)), ["a"], 30, up="x")
    with pytest.raises(ValueError):
        Clip(np.zeros((5, 1, 3)), ["a"], 30, root_velocity=[1, 0])


def test_variant_lengths_and_loops() -> None:
    base = {"walk": synthetic.walk(), "idle": synthetic.stand(seconds=2.0)}
    same = {"walk": synthetic.walk(heading_offset_deg=5), "idle": synthetic.stand(seconds=2.0)}
    assert check_variant(base, same).passed
    longer = {"walk": synthetic.walk(), "idle": synthetic.stand(seconds=2.1)}
    rep = check_variant(base, longer)
    assert rep["duration:idle"].passed is False and rep["duration:walk"].passed is True
    renamed = {"walk": synthetic.walk(), "idle2": synthetic.stand()}
    assert check_variant(base, renamed)["clip_names"].detail == {"missing": ["idle"], "extra": ["idle2"]}
    w = synthetic.walk()
    w.loop = False
    assert check_variant(base, {"walk": w, "idle": synthetic.stand()})["loop:walk"].passed is False


def test_rom_peak_to_peak_and_compare() -> None:
    a = synthetic.walk()
    r = rom.peak_to_peak(a, ["upperarm_l", "thigh_l"])
    assert 30 < r["upperarm_l"] < 45           # +-18 deg swing, the frame turns with the arm
    b = synthetic.walk(heading_offset_deg=0)
    assert rom.compare(a, b, ["upperarm_l"])["upperarm_l"] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        rom.peak_to_peak(synthetic.stand())


def test_rotation_helpers() -> None:
    rng = np.random.default_rng(0)
    q = rng.normal(size=(20, 4))
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    m = quat_to_mat(q)
    q2 = mat_to_quat(m)
    np.testing.assert_allclose(np.abs(np.sum(q * q2, axis=1)), 1.0, atol=1e-9)
    np.testing.assert_allclose(quat_to_mat(q[:, [1, 2, 3, 0]], order="xyzw"), m, atol=1e-12)
    a = axis_angle([0, 0, 1], 30)
    assert rot_angle(np.eye(3), a) == pytest.approx(30)
    # twist about Y of a rotation made of 40 deg twist then 25 deg swing about X
    r = axis_angle([1, 0, 0], 25) @ axis_angle([0, 1, 0], 40)
    assert twist_angle(np.eye(3), r, [0, 1, 0]) == pytest.approx(40, abs=1e-6)
    assert twist_angle(np.eye(3), axis_angle([1, 0, 0], 25), [0, 1, 0]) == pytest.approx(0, abs=1e-6)
    assert runs([0, 1, 1, 0, 1]) == [(1, 2), (4, 4)]
    assert runs([]) == []


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good, bad = tmp_path / "good.bvh", tmp_path / "bad.bvh"
    write_flat_bvh(synthetic.walk(), str(good))
    write_flat_bvh(synthetic.walk(slide=0.3), str(bad))
    assert main([str(good), "--loop"]) == 0
    out = capsys.readouterr().out
    assert "### good: PASS" in out
    assert main([str(good), str(bad), "--json"]) == 1
    out = capsys.readouterr().out
    assert '"clip": "bad"' in out
    assert main([str(bad), "--contact-height", "0.012", "--details", "--expect-speed", "1.2"]) == 1
