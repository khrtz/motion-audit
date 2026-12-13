"""Print the README's detection table: each synthetic fault, the check meant to catch it, and which
gates fail. Every number comes from running motion-audit on motion_audit.synthetic clips.

    python scripts/synthetic_table.py
"""
from __future__ import annotations

import sys

from motion_audit import audit, synthetic
from motion_audit.report import _fmt

CASES = [
    ("clean walk, root motion in the clip", dict(), None),
    ("clean walk, in place + game velocity", dict(in_place=True), None),
    ("planted feet drift 5 % of speed", dict(slide=0.05), "foot_speed_ratio:mean_ratio"),
    ("planted feet drift 30 % of speed", dict(slide=0.3), "foot_slide_moving"),
    ("body turned 40° from travel", dict(heading_offset_deg=40), "slide_heading_share"),
    ("loop does not close (hand 10 mm)", dict(seam_error_m=0.01), "loop_seam"),
    ("figure sunk 10 mm", dict(sink_m=0.01), "floor_penetration"),
    ("left knee bent backwards, 4 frames", dict(knee_reversal=range(10, 14)), "knee_reversal"),
    ("left arm twisted 150°, 3 frames", dict(twist_flip=range(20, 23)), "twist_flip"),
]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print("| clip (30 fps, 1.2 m/s, 1.8 s) | check aimed at | value | result | gates that fail |")
    print("|---|---|---:|---|---|")
    for label, kw, aim in CASES:
        rep = audit(synthetic.walk(**kw), expected_speed=1.2)
        fails = ", ".join(c.name for c in rep.failures) or "none"
        if aim is None:
            print(f"| {label} | all | | {'PASS' if rep.passed else 'FAIL'} | {fails} |")
            continue
        name, _, key = aim.partition(":")
        c = rep[name]
        val = f"{key} {_fmt(c.detail[key])}" if key else f"{_fmt(c.value)} {c.unit}"
        print(f"| {label} | {name} | {val} | {c.status} | {fails} |")
    for label, drift in (("standing, foot creeps 0.05 m/s", 0.05),):
        rep = audit(synthetic.stand(foot_drift_mps=drift))
        c = rep["foot_slide_standing"]
        fails = ", ".join(x.name for x in rep.failures) or "none"
        print(f"| {label} | foot_slide_standing | {_fmt(c.value)} {c.unit} | {c.status} | {fails} |")


if __name__ == "__main__":
    main()
