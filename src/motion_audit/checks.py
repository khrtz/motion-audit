"""The checks. Each takes a :class:`~motion_audit.clip.Clip` and :class:`Thresholds` and returns
one or more :class:`~motion_audit.report.Check`.

Feet are judged per *frame step* (between sample i and i + 1). A foot is planted over a step when
its contact point (the toe / ball joint, else the ankle) is within ``contact_height_m`` of its
resting height in both samples. Its *slide* is its horizontal travel in the world as shown
(clip motion plus, for in-place clips, the root motion the game adds) while planted: the ground
under a planted foot does not move.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .clip import Clip
from .kinematics import FloatArray, rot_angle, runs, steps, twist_angle, unit
from .report import Check
from .thresholds import Thresholds


# ---------------------------------------------------------------------------- feet
@dataclass
class Foot:
    """Per frame step quantities for one foot (arrays have ``frames - 1`` rows)."""

    side: str
    point: str
    height: FloatArray      # (frames,) height of the contact point
    rest: float             # resting height used for the contact test
    planted: np.ndarray     # (frames - 1,) bool
    v_foot: FloatArray      # world horizontal velocity of the contact point
    v_root: FloatArray      # world horizontal velocity of the root

    @property
    def v_rel(self) -> FloatArray:
        """Foot velocity relative to the root (what the clip itself does to the foot)."""
        return self.v_foot - self.v_root


def contact_point(clip: Clip, side: str) -> str | None:
    for role in ("toe_" + side, "ankle_" + side):
        if clip.has(role):
            return role
    return None


def feet(clip: Clip, th: Thresholds) -> list[Foot]:
    """The planted-foot analysis for both feet (feet without a toe or ankle are left out).

    Resting height: the floor plus the joint's ``ground_offset`` when given, else the 2nd
    percentile of the point's height over the clip."""
    world = clip.world_positions()
    v_root = clip.world_root_velocity()
    out = []
    for side in "lr":
        pt = contact_point(clip, side)
        if pt is None:
            continue
        h = clip.height(world[:, clip.index(pt)])
        off = clip.offset(pt, default=None)
        rest = clip.floor_height + off if off is not None else float(np.percentile(h, 2))
        c = h < rest + th.contact_height_m
        planted = c[:-1] & c[1:]
        v_foot = clip.horizontal(steps(world[:, clip.index(pt)])) / clip.dt
        out.append(Foot(side, pt, h, rest, planted, v_foot, v_root))
    return out


def _norm(v: FloatArray) -> FloatArray:
    return np.linalg.norm(v, axis=-1)


def foot_slide(clip: Clip, th: Thresholds) -> list[Check]:
    fs = feet(clip, th)
    if not fs:
        why = "no toe or ankle joints mapped"
        return [Check("foot_slide_total", None, "m", skipped=why),
                Check("foot_slide_moving", None, skipped=why),
                Check("foot_slide_standing", None, "m/s", skipped=why)]
    dt = clip.dt
    per_foot = {f.side: float(np.sum(_norm(f.v_foot)[f.planted]) * dt) for f in fs}
    total = sum(per_foot.values())
    travel = float(np.sum(_norm(fs[0].v_root)) * dt)
    planted_s = {f.side: float(np.sum(f.planted) * dt) for f in fs}
    out = [Check("foot_slide_total", total, "m",
                 detail={**{f"slide_{s}_m": v for s, v in per_foot.items()},
                         **{f"planted_{s}_s": v for s, v in planted_s.items()},
                         "root_travel_m": travel,
                         "slide_per_travel": total / travel if travel > 0.01 else float("nan")},
                 description="Horizontal ground travel of planted feet, summed over both feet.")]

    ratios, still = [], []
    for f in fs:
        vr = _norm(f.v_root)
        vf = _norm(f.v_foot)
        moving = vr > th.moving_speed_mps
        ratios.append(vf[f.planted & moving] / np.maximum(vr[f.planted & moving], th.moving_speed_mps))
        still.append(vf[f.planted & ~moving])
    r = np.concatenate(ratios)
    s = np.concatenate(still)
    if r.size:
        p95 = float(np.percentile(r, 95))
        out.append(Check("foot_slide_moving", p95, "x travel speed", f"<= {th.slide_p95_ratio_max:g}",
                         p95 <= th.slide_p95_ratio_max,
                         detail={"median": float(np.median(r)), "steps": int(r.size)},
                         description="95th percentile of planted-foot ground speed over travel speed."))
    else:
        out.append(Check("foot_slide_moving", None, "x travel speed", f"<= {th.slide_p95_ratio_max:g}",
                         skipped="no planted foot while the root travels"))
    if s.size:
        mx = float(np.max(s))
        out.append(Check("foot_slide_standing", mx, "m/s", f"<= {th.standing_drift_mps_max:g}",
                         mx <= th.standing_drift_mps_max,
                         detail={"max_mm_per_frame": mx * dt * 1000, "steps": int(s.size)},
                         description="Largest planted-foot ground speed while the root stands."))
    else:
        out.append(Check("foot_slide_standing", None, "m/s", f"<= {th.standing_drift_mps_max:g}",
                         skipped="no planted foot while the root stands"))
    return out


def foot_speed_ratio(clip: Clip, th: Thresholds) -> list[Check]:
    """Per stance (a run of planted steps while the root travels): root travel over the planted
    foot's travel relative to the root."""
    lo, hi = th.foot_speed_ratio_band
    limit = f">= {th.foot_speed_ratio_time_min:g} of stance time in {lo:g}-{hi:g}"
    fs = feet(clip, th)
    dt = clip.dt
    t_in = t_all = t_lo = t_hi = 0.0
    rsum = 0.0
    rt = 0.0
    n = 0
    for f in fs:
        moving = _norm(f.v_root) > th.moving_speed_mps
        for a, b in runs(f.planted & moving):
            t = (b - a + 1) * dt
            if t < th.min_stance_s:
                continue
            root = float(np.linalg.norm(np.sum(f.v_root[a:b + 1], axis=0) * dt))
            rel = float(np.linalg.norm(np.sum(f.v_rel[a:b + 1], axis=0) * dt))
            ratio = root / rel if rel > 1e-6 else float("inf")
            n += 1
            t_all += t
            if lo <= ratio <= hi:
                t_in += t
            elif ratio < lo:
                t_lo += t
            else:
                t_hi += t
            if np.isfinite(ratio):
                rsum += ratio * t
                rt += t
    if t_all == 0:
        return [Check("foot_speed_ratio", None, "of stance time", limit,
                      skipped="no stance while the root travels")]
    share = t_in / t_all
    return [Check("foot_speed_ratio", share, "of stance time", limit, share >= th.foot_speed_ratio_time_min,
                  detail={"stances": n, "stance_time_s": t_all, "mean_ratio": rsum / rt if rt else float("inf"),
                          "time_below_s": t_lo, "time_above_s": t_hi},
                  description="Root travel / planted-foot travel relative to the root, per stance.")]


def slide_causes(clip: Clip, th: Thresholds) -> list[Check]:
    """Split the slide of travelling frames into a speed part and a heading part.

    Per step, slide = |v_root + v_rel|. The speed part is ||v_root| - |v_rel|| (the stride is too
    short or long); the rest is the heading part (the stride points another way than the root
    travels, e.g. a body turned away from its direction of travel)."""
    fs = feet(clip, th)
    dt = clip.dt
    sp = hd = aligned = moving_t = 0.0
    cos_lim = np.cos(np.radians(th.stride_alignment_deg))
    for f in fs:
        vr, vrel = f.v_root, f.v_rel
        nr, nf = _norm(vr), _norm(vrel)
        m = f.planted & (nr > th.moving_speed_mps)
        slide = _norm(f.v_foot)[m] * dt
        speed_part = np.minimum(np.abs(nr[m] - nf[m]) * dt, slide)
        sp += float(np.sum(speed_part))
        hd += float(np.sum(slide - speed_part))
        ok = m & (nf > th.moving_speed_mps)
        if np.any(ok):
            c = -np.sum(vr[ok] * vrel[ok], axis=-1) / (nr[ok] * nf[ok])
            aligned += float(np.sum(c > cos_lim)) * dt
            moving_t += float(np.sum(ok)) * dt
    if sp + hd == 0 and moving_t == 0:
        return [Check("slide_heading_share", None, "of slide", skipped="no planted foot while the root travels")]
    share = hd / (sp + hd) if sp + hd > 0 else 0.0
    return [Check("slide_heading_share", share, "of slide",
                  detail={"speed_part_m": sp, "heading_part_m": hd,
                          f"stride_within_{th.stride_alignment_deg:g}deg":
                              aligned / moving_t if moving_t else float("nan")},
                  description="Share of travelling slide that comes from the stride pointing away from the travel.")]


def stance_speed(clip: Clip, th: Thresholds, expected_speed: float | None = None) -> list[Check]:
    """For locomotion clips: the planted foot should sweep back at a steady speed, and that speed
    should match the speed the character is moved at."""
    fs = feet(clip, th)
    speeds = np.concatenate([_norm(f.v_rel)[f.planted] for f in fs]) if fs else np.zeros(0)
    speeds = speeds[speeds > th.moving_speed_mps]
    if speeds.size < 3:
        why = "not a locomotion clip (planted feet do not sweep back)"
        return [Check("stance_speed_spread", None, skipped=why),
                Check("speed_match", None, skipped=why)]
    mean = float(np.mean(speeds))
    spread = float(np.max(np.abs(speeds - mean)) / mean)
    out = [Check("stance_speed_spread", spread, "x mean", f"<= {th.stance_speed_spread_max:g}",
                 spread <= th.stance_speed_spread_max, detail={"mean_mps": mean, "steps": int(speeds.size)},
                 description="Largest deviation of the planted foot's sweep speed from its mean.")]
    if expected_speed is None:
        out.append(Check("speed_match", mean, "m/s", skipped="no expected speed given"))
    else:
        err = abs(mean - expected_speed) / expected_speed
        out.append(Check("speed_match", err, "relative error", f"<= {th.speed_match_tol:g}",
                         err <= th.speed_match_tol,
                         detail={"clip_mps": mean, "expected_mps": float(expected_speed)},
                         description="Clip stance speed against the speed the character is moved at."))
    return out


# ---------------------------------------------------------------------------- loops, floor
def loop_seam(clip: Clip, th: Thresholds) -> list[Check]:
    limit = f"<= {th.loop_seam_mm_max:g}"
    if not clip.loop:
        return [Check("loop_seam", None, "mm", limit, skipped="not a loop")]
    p = np.asarray(clip.positions)
    if clip.root_velocity is None:
        r = clip.root_track()
        if r is not None:
            p = p - r[:, None, :]
    if clip.loop_closed:
        d = np.linalg.norm(p[-1] - p[0], axis=-1)
        jump = np.linalg.norm((p[1] - p[0]) - (p[-1] - p[-2]), axis=-1) / clip.dt
    else:
        # the sample after the last is the first: the step across the seam should be as smooth
        # as the clip's own steps. Roughness of a step = its distance from the mean of its
        # neighbours; the seam is scored by how much rougher it is than the roughest inner step.
        seam = p[0] - p[-1]
        d_seam = np.linalg.norm(seam - 0.5 * ((p[-1] - p[-2]) + (p[1] - p[0])), axis=-1)
        st = p[1:] - p[:-1]
        # inner steps only: none of them touches the first or last two samples
        d_in = np.linalg.norm(st[2:-2] - 0.5 * (st[1:-3] + st[3:-1]), axis=-1).max(axis=0)
        d = np.maximum(d_seam - d_in, 0.0)
        jump = np.linalg.norm((p[1] - p[0]) - seam, axis=-1) / clip.dt
    j = int(np.argmax(d))
    mm = float(d[j] * 1000)
    return [Check("loop_seam", mm, "mm", limit, mm <= th.loop_seam_mm_max,
                  detail={"joint": clip.joint_names[j], "speed_jump_mps": float(np.max(jump)),
                          "speed_jump_joint": clip.joint_names[int(np.argmax(jump))]},
                  description="Joint position mismatch where the loop wraps (root travel removed).")]


def floor_penetration(clip: Clip, th: Thresholds) -> list[Check]:
    w = clip.world_positions()
    offs = np.array([clip.offset(n) or 0.0 for n in clip.joint_names])
    low = clip.height(w) - offs[None, :]
    fi, ji = np.unravel_index(int(np.argmin(low)), low.shape)
    f, j = int(fi), int(ji)
    mm = float(max(0.0, clip.floor_height - low[f, j]) * 1000)
    return [Check("floor_penetration", mm, "mm", f"<= {th.floor_penetration_mm_max:g}",
                  mm <= th.floor_penetration_mm_max,
                  detail={"joint": clip.joint_names[j], "frame": int(f)},
                  description="Deepest joint (minus its ground offset) below the floor.")]


# ---------------------------------------------------------------------------- knees
def _hinge(a: FloatArray, b: FloatArray, c: FloatArray) -> FloatArray:
    """Flexion (deg) at b of the chain a-b-c: 0 = straight."""
    u, v = unit(a - b), unit(c - b)
    return 180.0 - np.degrees(np.arccos(np.clip(np.sum(u * v, axis=-1), -1.0, 1.0)))


def knee_direction(clip: Clip, th: Thresholds) -> list[Check]:
    """Knee reversal (the knee bends backwards: its bend direction points behind the foot) and knee
    flips (the bend direction turns by more than ``knee_flip_deg`` within one frame)."""
    rev_total = flip_total = 0
    detail: dict[str, object] = {}
    judged = False
    body_fwd = clip.forward()
    for s in "lr":
        if not all(clip.has(r + "_" + s) for r in ("hip", "knee", "ankle")):
            continue
        hip, knee, ankle = clip.joint("hip_" + s), clip.joint("knee_" + s), clip.joint("ankle_" + s)
        if clip.has("toe_" + s):
            fwd = unit(clip.horizontal(clip.joint("toe_" + s) - ankle))
        elif body_fwd is not None:
            fwd = body_fwd
        else:
            continue
        judged = True
        flex = _hinge(hip, knee, ankle)
        axis = unit(ankle - hip)
        kv = knee - hip
        bend = unit(kv - np.sum(kv * axis, axis=-1, keepdims=True) * axis)
        ok = flex >= th.knee_min_flexion_deg
        rev = ok & (np.sum(bend * fwd, axis=-1) < 0)
        turn = np.degrees(np.arccos(np.clip(np.sum(bend[1:] * bend[:-1], axis=-1), -1.0, 1.0)))
        flip = ok[1:] & ok[:-1] & (turn > th.knee_flip_deg)
        rev_total += int(np.sum(rev))
        flip_total += int(np.sum(flip))
        detail[f"reversed_frames_{s}"] = np.flatnonzero(rev)[:8].tolist()
        detail[f"flip_steps_{s}"] = np.flatnonzero(flip)[:8].tolist()
        detail[f"max_turn_per_frame_{s}_deg"] = float(np.max(np.where(ok[1:] & ok[:-1], turn, 0.0)))
    if not judged:
        why = "needs hip, knee, ankle and a toe or both hips"
        return [Check("knee_reversal", None, "frames", skipped=why), Check("knee_flip", None, "steps", skipped=why)]
    rev_d = {k: v for k, v in detail.items() if k.startswith("reversed")}
    flip_d = {k: v for k, v in detail.items() if not k.startswith("reversed")}
    return [Check("knee_reversal", rev_total, "frames", "0", rev_total == 0, detail=rev_d,
                  description="Frames where a bent knee points backwards (relative to its foot)."),
            Check("knee_flip", flip_total, "steps", "0", flip_total == 0, detail=flip_d,
                  description=f"Frame steps where a knee's bend direction turns > {th.knee_flip_deg:g} deg.")]


# ---------------------------------------------------------------------------- twist
def twist_flip(clip: Clip, th: Thresholds) -> list[Check]:
    limit = f"<= {th.twist_flip_deg:g}"
    if clip.rotations is None:
        return [Check("twist_flip", None, "deg/frame", limit, skipped="no rotations")]
    r = np.asarray(clip.rotations)
    ang = rot_angle(r[:-1], r[1:])                      # (frames - 1, joints)
    ii, jj = np.unravel_index(int(np.argmax(ang)), ang.shape)
    i, j = int(ii), int(jj)
    worst = float(ang[i, j])
    detail: dict[str, object] = {"joint": clip.joint_names[j], "step": int(i),
                                 "steps_over_limit": int(np.sum(ang > th.twist_flip_deg))}
    if clip.parents is not None:
        kids = [c for c, p in enumerate(clip.parents) if p == j]
        if kids:
            p = np.asarray(clip.positions)
            axis = p[i + 1, kids[0]] - p[i + 1, j]
            if np.linalg.norm(axis) > 1e-9:
                detail["twist_part_deg"] = float(twist_angle(r[i, j], r[i + 1, j], axis))
    return [Check("twist_flip", worst, "deg/frame", limit, worst <= th.twist_flip_deg, detail=detail,
                  description="Largest rotation of any joint between two samples.")]


# ---------------------------------------------------------------------------- range of motion
def joint_rom(clip: Clip, th: Thresholds) -> list[Check]:
    bad = 0
    detail: dict[str, object] = {}
    judged = False
    for s in "lr":
        for name, chain, max_deg in (("knee", ("hip", "knee", "ankle"), th.knee_flexion_max_deg),
                                     ("elbow", ("shoulder", "elbow", "wrist"), th.elbow_flexion_max_deg)):
            roles = [c + "_" + s for c in chain]
            if not all(clip.has(r) for r in roles):
                continue
            judged = True
            flex = _hinge(*(clip.joint(r) for r in roles))
            over = flex > max_deg
            bad += int(np.sum(over))
            detail[f"{name}_{s}_max_deg"] = float(np.max(flex))
    if not judged:
        return [Check("joint_rom", None, "frames", skipped="needs hip-knee-ankle or shoulder-elbow-wrist")]
    lim = f"0 (knee <= {th.knee_flexion_max_deg:g} deg, elbow <= {th.elbow_flexion_max_deg:g} deg)"
    return [Check("joint_rom", bad, "frames", lim, bad == 0, detail=detail,
                  description="Frames where a knee or elbow bends past its limit.")]
