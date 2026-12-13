"""Each check against analytic clips with one known fault."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from motion_audit import DEFAULT, Clip, audit, synthetic

GATES = ["foot_slide_moving", "foot_speed_ratio", "stance_speed_spread", "speed_match", "loop_seam",
         "floor_penetration", "knee_reversal", "knee_flip", "twist_flip", "joint_rom"]


@pytest.mark.parametrize("in_place", [False, True])
def test_clean_walk_passes_every_gate(in_place: bool) -> None:
    rep = audit(synthetic.walk(in_place=in_place), expected_speed=1.2)
    assert rep.passed, rep.to_markdown(details=True)
    for name in GATES:
        assert rep[name].passed is True, name
    assert rep["foot_speed_ratio"].value == pytest.approx(1.0)
    assert rep["slide_heading_share"].value == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize("in_place", [False, True])
def test_sliding_feet_are_caught(in_place: bool) -> None:
    rep = audit(synthetic.walk(slide=0.3, in_place=in_place))
    assert rep["foot_slide_moving"].passed is False
    assert rep["foot_slide_moving"].value == pytest.approx(0.3, abs=0.02)
    assert rep["foot_speed_ratio"].passed is False
    assert rep["foot_speed_ratio"].detail["mean_ratio"] == pytest.approx(1 / 0.7, rel=0.05)
    clean = audit(synthetic.walk(in_place=in_place))
    assert rep["foot_slide_total"].value > 20 * clean["foot_slide_total"].value


def test_small_slide_inside_the_band_still_shows_in_the_ratio() -> None:
    rep = audit(synthetic.walk(slide=0.05))
    assert rep["foot_speed_ratio"].detail["mean_ratio"] == pytest.approx(1 / 0.95, rel=0.02)
    assert rep["foot_speed_ratio"].passed is True
    assert 0.05 <= rep["foot_slide_moving"].value <= 0.10
    assert rep["foot_slide_moving"].value > audit(synthetic.walk())["foot_slide_moving"].value


@pytest.mark.parametrize("in_place", [False, True])
def test_body_turned_from_travel_is_a_heading_slide(in_place: bool) -> None:
    rep = audit(synthetic.walk(heading_offset_deg=40, in_place=in_place))
    assert rep["foot_slide_moving"].passed is False
    # the stride has the right length, it points the wrong way
    assert rep["foot_speed_ratio"].passed is True
    assert rep["slide_heading_share"].value > 0.9
    assert rep["slide_heading_share"].detail["stride_within_30deg"] < 0.05
    ok = audit(synthetic.walk(heading_offset_deg=20, in_place=in_place))
    assert ok["slide_heading_share"].detail["stride_within_30deg"] > 0.95


def test_speed_match_against_game_speed() -> None:
    clip = synthetic.walk(in_place=True)
    assert audit(clip, expected_speed=1.2)["speed_match"].passed is True
    assert audit(clip, expected_speed=1.1)["speed_match"].passed is True      # 9 % off
    assert audit(clip, expected_speed=1.4)["speed_match"].passed is False
    assert audit(clip)["speed_match"].skipped


def test_loop_seam() -> None:
    assert audit(synthetic.walk())["loop_seam"].value == pytest.approx(0.0, abs=1e-6)
    rep = audit(synthetic.walk(seam_error_m=0.01))
    assert rep["loop_seam"].passed is False
    assert rep["loop_seam"].value == pytest.approx(10.0, abs=0.01)
    assert rep["loop_seam"].detail["joint"] == "hand_l"
    assert audit(synthetic.walk(seam_error_m=0.0015))["loop_seam"].passed is True


def test_open_loop_convention() -> None:
    c = synthetic.walk()
    p = np.asarray(c.positions)[:-1]          # drop the repeated last frame
    open_clip = Clip(p, c.joint_names, c.fps, loop=True, loop_closed=False)
    assert audit(open_clip)["loop_seam"].passed is True
    bad = p.copy()
    bad[-1, c.index("hand_l"), 0] += 0.01       # one joint pops at the wrap
    assert audit(Clip(bad, c.joint_names, c.fps, loop=True, loop_closed=False))["loop_seam"].passed is False


def test_floor_penetration() -> None:
    rep = audit(synthetic.walk(sink_m=0.01))
    assert rep["floor_penetration"].value == pytest.approx(10.0, abs=0.01)
    assert rep["floor_penetration"].passed is False
    assert audit(synthetic.walk(sink_m=0.004))["floor_penetration"].passed is True


def test_knee_reversal_and_flip() -> None:
    rep = audit(synthetic.walk(knee_reversal=range(10, 14)))
    assert rep["knee_reversal"].value == 4
    assert rep["knee_reversal"].detail["reversed_frames_l"] == [10, 11, 12, 13]
    assert rep["knee_flip"].value == 2                   # into and out of the reversed span
    assert rep["knee_flip"].detail["flip_steps_l"] == [9, 13]


def test_knee_check_without_toes_uses_the_hips() -> None:
    c = synthetic.walk(knee_reversal=range(10, 14))
    keep = [i for i, n in enumerate(c.joint_names) if not n.startswith("ball")]
    c2 = Clip(np.asarray(c.positions)[:, keep], [c.joint_names[i] for i in keep], c.fps)
    assert audit(c2)["knee_reversal"].value == 4


def test_twist_flip() -> None:
    clean = audit(synthetic.walk())["twist_flip"]
    assert clean.passed is True and clean.value < 20
    rep = audit(synthetic.walk(twist_flip=range(20, 23)))["twist_flip"]
    assert rep.passed is False
    assert rep.value == pytest.approx(150, abs=5)
    assert rep.detail["joint"] in ("upperarm_l", "lowerarm_l", "hand_l")
    assert rep.detail["twist_part_deg"] == pytest.approx(150, abs=5)
    assert rep.detail["steps_over_limit"] >= 2
    assert audit(synthetic.stand())["twist_flip"].skipped


def test_standing_drift() -> None:
    assert audit(synthetic.stand())["foot_slide_standing"].passed is True
    rep = audit(synthetic.stand(foot_drift_mps=0.05))
    assert rep["foot_slide_standing"].passed is False
    assert rep["foot_slide_standing"].value == pytest.approx(0.05, rel=1e-6)
    assert audit(synthetic.stand(foot_drift_mps=0.02))["foot_slide_standing"].passed is True


def test_joint_rom() -> None:
    c = synthetic.stand()
    p = np.asarray(c.positions).copy()
    j = {n: i for i, n in enumerate(c.joint_names)}
    # fold the left knee: ankle pulled up behind, next to the hip
    knee = p[:, j["calf_l"]]
    p[20:30, j["foot_l"]] = knee[20:30] + [0.0, 0.43 * np.cos(np.radians(10)), -0.43 * np.sin(np.radians(10))]
    rep = audit(Clip(p, c.joint_names, c.fps), only=["joint_rom"])
    assert rep["joint_rom"].value == 10
    assert rep["joint_rom"].passed is False


def test_contact_tolerance_matters_for_a_skimming_swing() -> None:
    clip = synthetic.walk(skim_height=0.018)
    tight = audit(clip)
    loose = audit(clip, replace(DEFAULT, contact_height_m=0.025))
    assert tight["foot_slide_moving"].passed is True
    assert loose["foot_slide_moving"].passed is False
    assert loose["foot_slide_total"].value > 10 * tight["foot_slide_total"].value


def test_only_and_report_output() -> None:
    rep = audit(synthetic.walk(), only=["loop_seam"])
    assert [c.name for c in rep] == ["loop_seam"]
    md = audit(synthetic.walk(slide=0.3)).to_markdown(details=True)
    assert "| foot_slide_moving |" in md and "FAIL" in md
    d = rep.to_dict()
    assert d["passed"] is True and d["checks"][0]["name"] == "loop_seam"
    assert '"loop_seam"' in rep.to_json()


def test_missing_roles_skip_instead_of_failing() -> None:
    c = synthetic.walk()
    p = np.asarray(c.positions)[:, :1]
    rep = audit(Clip(p, ["pelvis"], c.fps))
    assert rep.passed
    assert rep["foot_slide_total"].skipped and rep["knee_reversal"].skipped
