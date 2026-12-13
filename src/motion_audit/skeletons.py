"""Bone naming: which joint of a skeleton plays which role (hips, knee, ankle, toe, ...).

The checks only need a handful of joints. A *role map* is ``{role: joint name}``; roles that a
skeleton lacks are simply left out and the checks that need them are skipped.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

#: Roles the checks look for. ``toe`` is the ball of the foot (where the foot bends), the point
#: that stays put while a foot is planted.
ROLES: tuple[str, ...] = (
    "hips",
    "hip_l", "knee_l", "ankle_l", "toe_l",
    "hip_r", "knee_r", "ankle_r", "toe_r",
    "shoulder_l", "elbow_l", "wrist_l",
    "shoulder_r", "elbow_r", "wrist_r",
)


def _sided(template: Mapping[str, tuple[str, str]], extra: Mapping[str, str]) -> dict[str, str]:
    out = dict(extra)
    for role, (left, right) in template.items():
        out[role + "_l"] = left
        out[role + "_r"] = right
    return out


#: Mixamo (also the common CMU-style BVH names; the ``mixamorig:`` prefix is ignored).
MIXAMO: dict[str, str] = _sided(
    {
        "hip": ("LeftUpLeg", "RightUpLeg"),
        "knee": ("LeftLeg", "RightLeg"),
        "ankle": ("LeftFoot", "RightFoot"),
        "toe": ("LeftToeBase", "RightToeBase"),
        "shoulder": ("LeftArm", "RightArm"),
        "elbow": ("LeftForeArm", "RightForeArm"),
        "wrist": ("LeftHand", "RightHand"),
    },
    {"hips": "Hips"},
)

#: Quaternius Universal Animation Library (CC0) and other rigs with Unreal-mannequin style names.
UAL: dict[str, str] = _sided(
    {
        "hip": ("thigh_l", "thigh_r"),
        "knee": ("calf_l", "calf_r"),
        "ankle": ("foot_l", "foot_r"),
        "toe": ("ball_l", "ball_r"),
        "shoulder": ("upperarm_l", "upperarm_r"),
        "elbow": ("lowerarm_l", "lowerarm_r"),
        "wrist": ("hand_l", "hand_r"),
    },
    {"hips": "pelvis"},
)

SKELETONS: dict[str, dict[str, str]] = {"mixamo": MIXAMO, "ual": UAL}


def normalize_name(name: str) -> str:
    """Lower-case a bone name and drop namespace prefixes (``mixamorig:Hips`` -> ``hips``,
    ``mixamorig1_Hips`` -> ``hips``, ``Armature|pelvis`` -> ``pelvis``)."""
    n = name
    for sep in (":", "|"):
        if sep in n:
            n = n.rsplit(sep, 1)[1]
    low = n.lower()
    if low.startswith("mixamorig"):
        rest = n[len("mixamorig"):].lstrip("0123456789")
        n = rest.lstrip("_")
    return n.lower()


def match(names: Iterable[str], mapping: Mapping[str, str]) -> dict[str, str]:
    """Roles of ``mapping`` whose bone is in ``names`` (compared after :func:`normalize_name`).
    The returned map uses the names as they appear in ``names``."""
    by_norm: dict[str, str] = {}
    for n in names:
        by_norm.setdefault(normalize_name(n), n)
    out = {}
    for role, bone in mapping.items():
        hit = by_norm.get(normalize_name(bone))
        if hit is not None:
            out[role] = hit
    return out


def resolve(names: Iterable[str], skeleton: str | Mapping[str, str] = "auto") -> dict[str, str]:
    """Role map for a list of joint names.

    ``skeleton`` is ``"auto"`` (the built-in naming that matches the most roles), the name of a
    built-in naming (``"mixamo"``, ``"ual"``), ``"roles"`` (the joints are named after the roles
    themselves), or a mapping ``{role: joint name}``."""
    names = list(names)
    if isinstance(skeleton, Mapping):
        missing = [b for b in skeleton.values() if b not in names]
        if missing:
            raise KeyError(f"joints not in the clip: {missing}")
        unknown = [r for r in skeleton if r not in ROLES]
        if unknown:
            raise KeyError(f"unknown roles {unknown}; roles are {list(ROLES)}")
        return dict(skeleton)
    if skeleton == "roles":
        return {r: r for r in ROLES if r in names}
    if skeleton == "auto":
        best: dict[str, str] = {r: r for r in ROLES if r in names}
        for mapping in SKELETONS.values():
            m = match(names, mapping)
            if len(m) > len(best):
                best = m
        return best
    if skeleton not in SKELETONS:
        raise KeyError(f"unknown skeleton {skeleton!r}; built-in: {sorted(SKELETONS)}, 'auto', 'roles'")
    return match(names, SKELETONS[skeleton])
