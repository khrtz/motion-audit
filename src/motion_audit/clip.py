"""The input: joint positions over time, plus what the checks need to read them."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import ArrayLike

from . import skeletons
from .kinematics import FloatArray, unit

_AXES = {"x": 0, "y": 1, "z": 2}


@dataclass
class Clip:
    """One animation clip. Array arguments may be any array-like; they are stored as float arrays.

    Args:
        positions: world-space joint positions, ``(frames, joints, 3)``, in metres.
        joint_names: one name per joint.
        fps: samples per second.
        skeleton: how to find the roles (hips, knee, ankle, toe, ...): ``"auto"``, ``"mixamo"``,
            ``"ual"``, ``"roles"`` or a mapping ``{role: joint name}``. See :mod:`motion_audit.skeletons`.
        rotations: optional world-space joint rotations, ``(frames, joints, 3, 3)``. Needed only
            for the twist-flip check.
        parents: optional parent index per joint (-1 for a root). Lets the twist check split a
            rotation into swing and twist about the bone.
        up: the vertical axis, ``"y"`` (BVH, glTF) or ``"z"``.
        loop: the clip is a loop. By default its last sample repeats the first (``loop_closed``).
        loop_closed: for a loop, whether the last sample is a copy of the first (as most exporters
            bake loops). If False, the sample after the last would be the first.
        root_velocity: for an in-place clip, the velocity (m/s) at which the game moves the
            character, ``(3,)`` or ``(frames, 3)``. When given, feet are judged in the world the
            game shows (clip motion + root motion). Leave None when the clip carries its own
            root motion (the hips travel in ``positions``).
        floor_height: height of the ground.
        ground_offset: per joint (name or role), the distance from the joint centre down to the
            skin or sole below it at rest (e.g. ``{"toe_l": 0.02}``). Used for floor penetration
            and as the resting height of the contact points. Missing joints count as 0.
        name: label used in reports.
    """

    positions: FloatArray
    joint_names: Sequence[str]
    fps: float
    skeleton: str | Mapping[str, str] = "auto"
    rotations: FloatArray | None = None
    parents: Sequence[int] | None = None
    up: str = "y"
    loop: bool = False
    loop_closed: bool = True
    root_velocity: FloatArray | None = None
    floor_height: float = 0.0
    ground_offset: Mapping[str, float] = field(default_factory=dict)
    name: str = "clip"

    def __post_init__(self) -> None:
        p = np.asarray(self.positions, float)
        if p.ndim != 3 or p.shape[2] != 3:
            raise ValueError(f"positions must be (frames, joints, 3), got {p.shape}")
        if p.shape[0] < 3:
            raise ValueError("a clip needs at least 3 frames")
        self.positions = p
        self.joint_names: list[str] = [str(n) for n in self.joint_names]
        if len(self.joint_names) != p.shape[1]:
            raise ValueError(f"{len(self.joint_names)} names for {p.shape[1]} joints")
        if self.fps <= 0:
            raise ValueError("fps must be positive")
        if self.up not in ("y", "z"):
            raise ValueError("up must be 'y' or 'z'")
        if self.rotations is not None:
            r = np.asarray(self.rotations, float)
            if r.shape != p.shape[:2] + (3, 3):
                raise ValueError(f"rotations must be (frames, joints, 3, 3), got {r.shape}")
            self.rotations = r
        if self.parents is not None:
            self.parents = [int(i) for i in self.parents]
            if len(self.parents) != p.shape[1]:
                raise ValueError("one parent index per joint")
        if self.root_velocity is not None:
            v = np.asarray(self.root_velocity, float)
            if v.shape == (3,):
                v = np.broadcast_to(v, (p.shape[0], 3)).copy()
            if v.shape != (p.shape[0], 3):
                raise ValueError("root_velocity must be (3,) or (frames, 3)")
            self.root_velocity = v
        self.roles: dict[str, str] = skeletons.resolve(self.joint_names, self.skeleton)
        self._index = {n: i for i, n in enumerate(self.joint_names)}

    # ------------------------------------------------------------------ basics
    @property
    def n_frames(self) -> int:
        return int(np.asarray(self.positions).shape[0])

    @property
    def dt(self) -> float:
        return 1.0 / self.fps

    @property
    def duration(self) -> float:
        """Seconds from the first to the last sample."""
        return (self.n_frames - 1) / self.fps

    @property
    def up_index(self) -> int:
        return _AXES[self.up]

    def has(self, role_or_name: str) -> bool:
        return role_or_name in self.roles or role_or_name in self._index

    def index(self, role_or_name: str) -> int:
        """Joint index of a role (``"knee_l"``) or a joint name."""
        if role_or_name in self.roles:
            return self._index[self.roles[role_or_name]]
        if role_or_name in self._index:
            return self._index[role_or_name]
        raise KeyError(f"{role_or_name!r} is neither a mapped role nor a joint of {self.name!r}")

    def joint(self, role_or_name: str) -> FloatArray:
        """Positions ``(frames, 3)`` of a role or joint."""
        return np.asarray(self.positions)[:, self.index(role_or_name)]

    def offset(self, role_or_name: str, default: float | None = 0.0) -> float | None:
        """The ground offset of a joint (looked up by role, then by joint name), else ``default``."""
        go = self.ground_offset
        if role_or_name in go:
            return float(go[role_or_name])
        name = self.joint_names[self.index(role_or_name)]
        for role, n in self.roles.items():
            if n == name and role in go:
                return float(go[role])
        if name in go:
            return float(go[name])
        return default

    # ------------------------------------------------------------------ geometry
    def height(self, p: ArrayLike) -> FloatArray:
        return np.asarray(p, float)[..., self.up_index]

    def horizontal(self, p: ArrayLike) -> FloatArray:
        """``p`` with its vertical component set to 0."""
        q = np.array(p, float, copy=True)
        q[..., self.up_index] = 0.0
        return q

    @property
    def up_vector(self) -> FloatArray:
        v = np.zeros(3)
        v[self.up_index] = 1.0
        return v

    def root_track(self) -> FloatArray | None:
        """Horizontal travel of the hips ``(frames, 3)``, or None without a hips joint."""
        if not self.has("hips"):
            return None
        h = self.horizontal(self.joint("hips"))
        return h - h[0]

    def forward(self) -> FloatArray | None:
        """Body forward per frame (unit, horizontal) from the hip joints: ``(left - right) x up``.
        Right-handed axes assumed (BVH, glTF, Blender)."""
        if not (self.has("hip_l") and self.has("hip_r")):
            return None
        f = np.cross(self.joint("hip_l") - self.joint("hip_r"), self.up_vector)
        return unit(self.horizontal(f))

    def world_root_velocity(self) -> FloatArray:
        """Per frame step ``(frames - 1, 3)``: the horizontal velocity of the root as shown.

        With ``root_velocity`` (an in-place clip moved by the game) that velocity; otherwise the
        hips' own horizontal velocity; zeros without hips."""
        if self.root_velocity is not None:
            v = np.asarray(self.root_velocity)
            return self.horizontal(0.5 * (v[1:] + v[:-1]))
        r = self.root_track()
        if r is None:
            return np.zeros((self.n_frames - 1, 3))
        return (r[1:] - r[:-1]) / self.dt

    def world_positions(self) -> FloatArray:
        """Positions as shown: with ``root_velocity`` the integrated root travel is added."""
        p = np.asarray(self.positions)
        if self.root_velocity is None:
            return p
        v = self.horizontal(np.asarray(self.root_velocity))
        travel = np.concatenate([[np.zeros(3)], np.cumsum(0.5 * (v[1:] + v[:-1]) * self.dt, axis=0)])
        return p + travel[:, None, :]
