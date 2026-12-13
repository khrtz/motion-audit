"""Named defaults for every check. Where each value comes from: docs/thresholds.md."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Thresholds:
    # --- contact ---------------------------------------------------------------------------
    #: A foot point within this height of its resting height counts as planted (m). 2.5 cm
    #: counted a low swing foot as planted and roughly doubled one character type's total slide.
    contact_height_m: float = 0.012
    #: The root counts as travelling above this horizontal speed (m/s).
    moving_speed_mps: float = 0.3

    # --- foot slide -----------------------------------------------------------------------
    #: While travelling: 95th percentile of (planted foot ground speed / travel speed).
    slide_p95_ratio_max: float = 0.10
    #: While standing: largest planted foot ground speed (m/s). 0.03 m/s = 1.0 mm per frame at 30 fps.
    standing_drift_mps_max: float = 0.03

    # --- foot speed ratio -----------------------------------------------------------------
    #: Per stance: root travel / planted foot travel relative to the root. 1 = the clip sweeps
    #: the foot back exactly as fast as the ground goes by.
    foot_speed_ratio_band: tuple[float, float] = (0.9, 1.1)
    #: Share of stance time that should have its ratio inside the band.
    foot_speed_ratio_time_min: float = 0.95
    #: Stances shorter than this are not scored (s).
    min_stance_s: float = 0.05
    #: Stride direction counts as aligned with the travel within this angle (deg). Informational.
    stride_alignment_deg: float = 30.0

    # --- locomotion clip ------------------------------------------------------------------
    #: Planted foot speed relative to the root: largest deviation from its mean, over the mean.
    stance_speed_spread_max: float = 0.25
    #: Clip stance speed vs. the speed the game moves the character at (relative).
    speed_match_tol: float = 0.10

    # --- loops ----------------------------------------------------------------------------
    #: Largest joint position mismatch at the loop seam (mm).
    loop_seam_mm_max: float = 2.0

    # --- floor ----------------------------------------------------------------------------
    #: Deepest point below the floor (mm).
    floor_penetration_mm_max: float = 5.0

    # --- knees ----------------------------------------------------------------------------
    #: Knee bend below this (deg) has no reliable direction; such frames are not judged.
    knee_min_flexion_deg: float = 10.0
    #: The knee's bend direction turning by more than this in one frame is a flip (deg).
    knee_flip_deg: float = 90.0

    # --- twist ----------------------------------------------------------------------------
    #: A joint rotating more than this in one frame is a flip (deg per frame).
    twist_flip_deg: float = 90.0

    # --- range of motion ------------------------------------------------------------------
    #: Hinge joints bent beyond these (deg, 0 = straight) are out of range.
    knee_flexion_max_deg: float = 160.0
    elbow_flexion_max_deg: float = 160.0

    # --- variants -------------------------------------------------------------------------
    #: Clip lengths of a variant must match the base within this (s).
    duration_tol_s: float = 0.02


DEFAULT = Thresholds()
