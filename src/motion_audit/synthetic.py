"""Analytic test clips: a walking and a standing figure built from formulas, with switches that
put in one known fault each (slide, turned body, loop seam, sunk body, reversed knee, twist flip).

Axes as in glTF: +Y up, the figure faces +Z, its left is +X. Metres, seconds. Joint names follow
the UAL / Unreal-mannequin naming, so ``skeleton="auto"`` finds the roles.
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .clip import Clip
from .kinematics import FloatArray, axis_angle, unit

JOINTS: list[str] = ["pelvis", "thigh_l", "calf_l", "foot_l", "ball_l", "thigh_r", "calf_r", "foot_r", "ball_r",
                     "spine_03", "head", "upperarm_l", "lowerarm_l", "hand_l", "upperarm_r", "lowerarm_r", "hand_r"]
PARENTS: list[int] = [-1, 0, 1, 2, 3, 0, 5, 6, 7, 0, 9, 9, 11, 12, 9, 14, 15]

# body measures (m)
HIP_Y = 0.88          # hip joint height, mean
HIP_BOB = 0.02        # hips are highest at mid stance, lowest in double support
HIP_HALF = 0.09       # hip joint to the midline
THIGH, SHIN = 0.44, 0.43
ANKLE_Y, TOE_Y, FOOT = 0.08, 0.025, 0.13   # joint heights at rest, ankle to ball distance
CHEST = 0.50          # hip joint height to the shoulder line
SHOULDER_HALF = 0.18
UPPER_ARM, FOREARM = 0.28, 0.26

#: Distance from each foot joint down to the sole (for ``Clip.ground_offset``).
GROUND_OFFSET: dict[str, float] = {"foot_l": ANKLE_Y, "foot_r": ANKLE_Y, "ball_l": TOE_Y, "ball_r": TOE_Y}


def _smooth(w: FloatArray) -> FloatArray:
    return w * w * (3 - 2 * w)


def _ik(hip: FloatArray, ankle: FloatArray, pole: FloatArray) -> FloatArray:
    d_vec = ankle - hip
    d = np.minimum(np.linalg.norm(d_vec, axis=-1, keepdims=True), THIGH + SHIN - 1e-6)
    u = d_vec / np.linalg.norm(d_vec, axis=-1, keepdims=True)
    x = (THIGH ** 2 - SHIN ** 2 + d ** 2) / (2 * d)
    h = np.sqrt(np.maximum(THIGH ** 2 - x ** 2, 0.0))
    pp = unit(pole - np.sum(pole * u, axis=-1, keepdims=True) * u)
    return hip + x * u + h * pp


def _frames(a: FloatArray, b: FloatArray, ref: FloatArray) -> FloatArray:
    """Rotation with +Y along a->b and +X towards ``ref`` (columns x, y, z)."""
    y = unit(b - a)
    x = unit(ref - np.sum(ref * y, axis=-1, keepdims=True) * y)
    z = np.cross(x, y)
    return np.stack([x, y, z], axis=-1)


def _foot(t: FloatArray, phase: float, period: float, duty: float, speed: float, slide: float,
          swing_height: float, skim_height: float) -> tuple[FloatArray, FloatArray]:
    """World forward position and lift of one ankle."""
    uu = t / period - phase
    k = np.floor(uu)
    u = uu - k
    tc = (k + duty / 2 + phase) * period                   # mid-stance time of this cycle
    half = slide * speed * duty * period / 2
    z = speed * tc + slide * speed * (t - tc)
    lift = np.zeros_like(t)
    sw = u >= duty
    w = (u[sw] - duty) / (1 - duty)
    z0 = speed * tc[sw] + half
    z1 = speed * (tc[sw] + period) - half
    z[sw] = z0 + (z1 - z0) * _smooth(w)
    if skim_height > 0:
        # rise normally, then skim the ground at skim_height before setting down
        up = swing_height * np.sin(np.pi * np.minimum(w, 0.5))
        down = skim_height + (swing_height - skim_height) * 0.5 * (1 + np.cos(np.pi * (w - 0.5) / 0.4))
        last = skim_height * (1 - w) / 0.1
        lift[sw] = np.where(w < 0.5, up, np.where(w < 0.9, down, last))
    else:
        lift[sw] = swing_height * np.sin(np.pi * w)
    return z, lift


def walk(*, speed: float = 1.2, period: float = 0.9, duty: float = 0.6, fps: float = 30.0,
         strides: int = 2, in_place: bool = False, slide: float = 0.0, heading_offset_deg: float = 0.0,
         swing_height: float = 0.08, skim_height: float = 0.0, seam_error_m: float = 0.0,
         sink_m: float = 0.0, knee_reversal: Sequence[int] = (), twist_flip: Sequence[int] = (),
         twist_flip_deg: float = 150.0, name: str = "walk") -> Clip:
    """A walk cycle along +Z.

    Args:
        speed: travel speed (m/s). ``period``: seconds per stride (two steps). ``duty``: share of
            the stride a foot is planted.
        in_place: the hips stay over the origin and ``root_velocity`` carries the travel (as a
            game moves an in-place clip); otherwise the clip carries its own root motion.
        slide: planted feet drift forward at ``slide * speed`` (0 = clean; the foot-speed ratio
            becomes ``1 / (1 - slide)``).
        heading_offset_deg: the body (and its stride) is turned this far from the travel direction.
        swing_height: ankle lift at mid swing. ``skim_height``: if > 0, the swing foot skims the
            ground at this height before it lands (a low, fast swing).
        seam_error_m: the left hand drifts this far over the clip, so a loop no longer closes.
        sink_m: the whole figure is lowered by this much.
        knee_reversal: frame indices where the left knee bends backwards.
        twist_flip: frame indices where the left upper arm and forearm are twisted by
            ``twist_flip_deg`` about their own length (a twist that flips in one frame and back).
    """
    n = int(round(strides * period * fps)) + 1
    t = np.arange(n) / fps
    is_loop = abs(period * fps - round(period * fps)) < 1e-9
    up = np.array([0.0, 1.0, 0.0])
    fwd = np.array([0.0, 0.0, 1.0])
    lat = np.array([1.0, 0.0, 0.0])

    hip_y = HIP_Y + HIP_BOB * np.cos(4 * np.pi * (t / period - duty / 2))
    root_z = speed * t
    P = np.zeros((n, len(JOINTS), 3))
    J = {nm: i for i, nm in enumerate(JOINTS)}
    pelvis = np.stack([np.zeros(n), hip_y + 0.05, root_z], axis=-1)
    P[:, J["pelvis"]] = pelvis
    P[:, J["spine_03"]] = pelvis + [0, CHEST - 0.05, 0]
    P[:, J["head"]] = pelvis + [0, CHEST + 0.20, 0]

    for s, sx, phase in (("l", 1.0, 0.0), ("r", -1.0, 0.5)):
        hip = np.stack([np.full(n, sx * HIP_HALF), hip_y, root_z], axis=-1)
        z, lift = _foot(t, phase, period, duty, speed, slide, swing_height, skim_height)
        ankle = np.stack([np.full(n, sx * HIP_HALF), ANKLE_Y + lift, z], axis=-1)
        pole = np.broadcast_to(fwd, (n, 3)).copy()
        if s == "l" and len(knee_reversal):
            pole[list(knee_reversal)] = -fwd
        P[:, J["thigh_" + s]] = hip
        P[:, J["calf_" + s]] = _ik(hip, ankle, pole)
        P[:, J["foot_" + s]] = ankle
        P[:, J["ball_" + s]] = ankle + [0, TOE_Y - ANKLE_Y, FOOT]

    for s, sx, phase in (("l", 1.0, 0.5), ("r", -1.0, 0.0)):
        a = np.radians(18.0) * np.cos(2 * np.pi * (t / period - phase))
        sh = P[:, J["spine_03"]] + [sx * SHOULDER_HALF, 0, 0]
        d1 = np.stack([np.zeros(n), -np.cos(a), np.sin(a)], axis=-1)
        d2 = np.stack([np.zeros(n), -np.cos(a + 0.35), np.sin(a + 0.35)], axis=-1)
        P[:, J["upperarm_" + s]] = sh
        P[:, J["lowerarm_" + s]] = sh + UPPER_ARM * d1
        P[:, J["hand_" + s]] = sh + UPPER_ARM * d1 + FOREARM * d2

    # rotations: +Y along the bone towards the first child, +X towards the figure's left
    R = np.broadcast_to(np.eye(3), (n, len(JOINTS), 3, 3)).copy()
    ref = np.broadcast_to(lat, (n, 3))
    for j, nm in enumerate(JOINTS):
        kids = [c for c, p in enumerate(PARENTS) if p == j]
        if nm in ("pelvis", "spine_03"):
            continue
        if kids:
            R[:, j] = _frames(P[:, j], P[:, kids[0]], ref)
        else:
            R[:, j] = R[:, PARENTS[j]]
    if len(twist_flip):
        flip = axis_angle([0, 1, 0], twist_flip_deg)
        for nm in ("upperarm_l", "lowerarm_l", "hand_l"):
            j = J[nm]
            R[list(twist_flip), j] = R[list(twist_flip), j] @ flip

    if seam_error_m:
        P[:, J["hand_l"], 0] += seam_error_m * t / t[-1]

    # in place: take the travel out; then turn the body about its vertical axis
    P[:, :, 2] -= root_z[:, None]
    if heading_offset_deg:
        rot = axis_angle(up, heading_offset_deg)
        P = P @ rot.T
        R = np.einsum("ij,fkjl->fkil", rot, R)
    P[:, :, 1] -= sink_m
    root_velocity = None
    if in_place:
        root_velocity = speed * fwd
    else:
        P[:, :, 2] += root_z[:, None]
    return Clip(P, JOINTS, fps, rotations=R, parents=PARENTS, loop=is_loop, root_velocity=root_velocity,
                ground_offset=dict(GROUND_OFFSET), name=name)


def stand(*, seconds: float = 2.0, fps: float = 30.0, foot_drift_mps: float = 0.0, name: str = "stand") -> Clip:
    """A standing figure with a slight sway; ``foot_drift_mps`` makes the left foot creep sideways."""
    n = int(round(seconds * fps)) + 1
    t = np.arange(n) / fps
    w = walk(speed=0.0, fps=fps, strides=1)
    base = np.asarray(w.positions)[0]
    P = np.repeat(base[None], n, axis=0)
    J = {nm: i for i, nm in enumerate(JOINTS)}
    # put both feet flat, side by side, under the hips
    for s, sx in (("l", 1.0), ("r", -1.0)):
        P[:, J["foot_" + s]] = [sx * HIP_HALF, ANKLE_Y, 0.0]
        P[:, J["ball_" + s]] = [sx * HIP_HALF, TOE_Y, FOOT]
    sway = 0.01 * np.sin(2 * np.pi * t / seconds)
    upper = [J[k] for k in ("pelvis", "spine_03", "head", "upperarm_l", "lowerarm_l", "hand_l",
                            "upperarm_r", "lowerarm_r", "hand_r", "thigh_l", "thigh_r")]
    P[:, upper, 0] += sway[:, None]
    P[:, [J["foot_l"], J["ball_l"]], 0] += (foot_drift_mps * t)[:, None]
    for s in "lr":
        hip, ankle = P[:, J["thigh_" + s]], P[:, J["foot_" + s]]
        P[:, J["calf_" + s]] = _ik(hip, ankle, np.broadcast_to([0.0, 0.0, 1.0], (n, 3)))
    return Clip(P, JOINTS, fps, parents=PARENTS, ground_offset=dict(GROUND_OFFSET), name=name)
