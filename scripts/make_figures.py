"""Regenerate the README figures in docs/images/ from synthetic clips (and, for the bar chart,
the measured totals quoted in the README).

    pip install -e .[figures]
    python scripts/make_figures.py
"""
from __future__ import annotations

import os
from dataclasses import replace

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Rectangle  # noqa: E402

from motion_audit import DEFAULT, audit, synthetic  # noqa: E402
from motion_audit.checks import feet  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "images")
ACCENT = "#f47230"
INK = "#191919"
INK2 = "#666666"
GREY = "#b8b8b8"
LIGHT = "#e6e6e6"
NL = chr(10)
DPI = 100

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 14, "axes.titlesize": 15, "axes.labelsize": 14,
    "xtick.labelsize": 12, "ytick.labelsize": 12, "axes.edgecolor": GREY, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
})


def save(fig: plt.Figure, name: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name), dpi=DPI)
    plt.close(fig)
    print("wrote", os.path.join("docs", "images", name))


def shade(ax: plt.Axes, t: np.ndarray, planted: np.ndarray) -> None:
    from motion_audit.kinematics import runs
    for a, b in runs(planted):
        ax.axvspan(t[a], t[b + 1], color=LIGHT, lw=0, zorder=0)


# ------------------------------------------------------------------------------------- hero
def hero() -> None:
    clips = [("Clean walk", synthetic.walk()),
             ("Planted feet drift 30 %", synthetic.walk(slide=0.3))]
    fig, axes = plt.subplots(2, 2, figsize=(12, 6.2), sharex=True, gridspec_kw={"height_ratios": [1, 1.25]})
    for col, (title, clip) in enumerate(clips):
        rep = audit(clip)
        f = feet(clip, DEFAULT)[0]                      # left foot
        t = np.arange(clip.n_frames) / clip.fps
        tm = 0.5 * (t[1:] + t[:-1])
        ax = axes[0, col]
        shade(ax, t, f.planted)
        ax.plot(t, (f.height - f.rest) * 100, color=INK, lw=2)
        ax.axhline(DEFAULT.contact_height_m * 100, color=INK2, lw=1, ls="--")
        ax.text(0.03, DEFAULT.contact_height_m * 100 + 0.4, "contact limit 1.2 cm", ha="left", va="bottom",
                color=INK2, fontsize=12)
        ax.set_ylim(-0.5, 9.5)
        if col == 0:
            ax.set_ylabel("toe height\nabove rest (cm)")
        slide_m = rep["foot_slide_total"].detail["slide_l_m"]
        ax.set_title(f"{title}: left-foot slide {slide_m:.2f} m", loc="left", color=INK)
        ax = axes[1, col]
        shade(ax, t, f.planted)
        sp = np.linalg.norm(f.v_foot, axis=1)
        ax.plot(tm, sp, color=INK, lw=2)
        ax.fill_between(tm, 0, sp, where=f.planted, color=ACCENT, lw=0, step="mid", zorder=3)
        ax.set_ylim(0, 5.2)
        ax.set_xlabel("time (s)")
        if col == 0:
            ax.set_ylabel("toe ground\nspeed (m/s)")
        ax.text(0.98, 0.95, f"slide p95 / travel speed = {rep['foot_slide_moving'].value:.2f}"
                            f"  ({rep['foot_slide_moving'].status})",
                transform=ax.transAxes, ha="right", va="top", fontsize=12, color=INK)
    handles = [Rectangle((0, 0), 1, 1, color=LIGHT), Rectangle((0, 0), 1, 1, color=ACCENT)]
    fig.legend(handles, ["planted (toe within 1.2 cm of rest in both samples)",
                         "ground speed while planted = slide"],
               loc="lower center", ncol=2, frameon=False, fontsize=13)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    save(fig, "hero.png")


# ------------------------------------------------------------------------------------- paths
def paths() -> None:
    clips = [("Clean", synthetic.walk(strides=2)),
             ("Planted feet drift 30 %", synthetic.walk(strides=2, slide=0.3)),
             ("Body turned 40° away from the travel direction", synthetic.walk(strides=2, heading_offset_deg=40))]
    fig, axes = plt.subplots(3, 1, figsize=(12, 9.6), sharex=True)
    for ax, (title, clip) in zip(axes, clips):
        rep = audit(clip)
        w = clip.world_positions()
        for f in feet(clip, DEFAULT):
            p = w[:, clip.index(f.point)]
            ax.plot(p[:, 2], p[:, 0], color=GREY, lw=1.5, zorder=1)
            pl = np.zeros(clip.n_frames, bool)
            pl[:-1] |= f.planted
            pl[1:] |= f.planted
            ax.scatter(p[~pl, 2], p[~pl, 0], s=14, color=GREY, zorder=2, lw=0)
            ax.scatter(p[pl, 2], p[pl, 0], s=36, color=ACCENT, zorder=3, lw=0)
        ax.set_title(title, color=INK, loc="left")
        ax.text(1.02, 0.5, f"slide {rep['foot_slide_total'].value:.2f} m\n"
                           f"heading share {rep['slide_heading_share'].value:.2f}\n"
                           f"foot speed ratio\nin band {rep['foot_speed_ratio'].value:.0%} of stance",
                transform=ax.transAxes, fontsize=12.5, color=INK, va="center", linespacing=1.5)
        ax.set_ylim(-0.42, 0.42)
        ax.set_xlim(-0.2, 2.7)
        ax.set_aspect("equal", adjustable="box")
        ax.set_ylabel("sideways (m)")
    axes[-1].set_xlabel("forward (m), the direction of travel")
    handles = [plt.Line2D([], [], color=ACCENT, marker="o", lw=0, ms=7),
               plt.Line2D([], [], color=GREY, marker="o", lw=1.5, ms=4)]
    fig.legend(handles, ["toe sample while planted", "toe path in the air"], loc="lower center", ncol=2,
               frameon=False, fontsize=13)
    fig.suptitle("Toe paths seen from above (2 strides at 30 fps, both feet)", x=0.01, ha="left", color=INK,
                 fontsize=16)
    fig.tight_layout(rect=(0, 0.05, 0.98, 0.97))
    save(fig, "foot_paths.png")


# ------------------------------------------------------------------------------------- pipeline
def pipeline() -> None:
    fig = plt.figure(figsize=(12, 7.2))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 120)
    ax.set_ylim(0, 72)
    ax.axis("off")

    def box(x: float, y: float, w: float, h: float, title: str, body: str, accent: bool = False) -> None:
        ax.add_patch(Rectangle((x, y), w, h, fill=True, fc="white", ec=ACCENT if accent else INK2, lw=2))
        ax.text(x + 1.0, y + h - 1.6, title, fontsize=14, fontweight="bold", color=INK, va="top")
        ax.text(x + 1.0, y + h - 5.6, body, fontsize=11.5, color=INK, va="top", linespacing=1.45)

    def arrow(x0: float, y0: float, x1: float, y1: float) -> None:
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=18, color=INK2, lw=1.8))

    box(1, 38, 23, 30, "Clip", NL.join(["positions", "(frames, joints, 3) in m", "joint names -> roles",
                                        "(Mixamo, UAL, custom)", "fps, up axis", "optional: rotations,",
                                        "root velocity, loop flag,", "ground offsets"]))
    box(1, 4, 23, 28, "Loaders", NL.join(["BVH: own parser + FK", "glTF / GLB: keys sampled",
                                          "(LINEAR, STEP, CUBIC),", "FK over the node tree", "or your own arrays"]))
    arrow(12.5, 32.3, 12.5, 37.7)
    box(28, 38, 26, 30, "Per frame step", NL.join(["contact point:", "toe, else ankle", "planted: within 1.2 cm of",
                                                   "rest height, both samples", "v_foot: foot ground velocity",
                                                   "v_root: hips or game velocity", "v_rel = v_foot - v_root"]),
        accent=True)
    box(28, 4, 26, 28, "Pose geometry", NL.join(["knee bend direction", "vs. the foot", "knee, elbow hinge angles",
                                                 "joint rotation per frame,", "twist about the bone",
                                                 "seam: last vs. first sample", "lowest joint vs. floor"]))
    arrow(24.2, 55, 27.8, 55)
    arrow(24.2, 45, 27.8, 24)

    rows = [("foot_slide_moving", "planted ground speed / travel, p95", "<= 0.10"),
            ("foot_slide_standing", "planted ground speed, root still", "<= 0.03 m/s"),
            ("foot_speed_ratio", "stance time with ratio in 0.9-1.1", ">= 95 %"),
            ("slide_heading_share", "slide from a misaimed stride", "info"),
            ("stance_speed_spread", "foot sweep speed vs. its mean", "<= 25 %"),
            ("speed_match", "clip stance speed vs. game", "+-10 %"),
            ("loop_seam", "joint mismatch at the wrap", "<= 2 mm"),
            ("floor_penetration", "deepest joint below the floor", "<= 5 mm"),
            ("knee_reversal, _flip", "knee points back, turns > 90°", "0"),
            ("twist_flip", "joint rotation in one frame", "<= 90°"),
            ("joint_rom", "knee and elbow flexion", "<= 160°")]
    x0, y0, rh, w = 57.5, 66.5, 5.6, 62
    ax.text(x0, y0 + 2.4, "Report: value, limit, PASS / FAIL / info", fontsize=14, fontweight="bold", color=INK)
    for i, (n, what, lim) in enumerate(rows):
        y = y0 - (i + 1) * rh
        ax.add_patch(Rectangle((x0, y), w, rh, fc=LIGHT if i % 2 == 0 else "white", ec="none"))
        ax.text(x0 + 0.8, y + rh / 2, n, fontsize=11.5, color=INK, va="center", family="DejaVu Sans Mono")
        ax.text(x0 + 22.5, y + rh / 2, what, fontsize=11.5, color=INK2, va="center")
        ax.text(x0 + w - 0.6, y + rh / 2, lim, fontsize=11.5, color=INK, va="center", ha="right")
    arrow(54.2, 55, 57.3, 55)
    arrow(54.2, 18, 57.3, 18)
    save(fig, "pipeline.png")


# ------------------------------------------------------------------------------------- measured
def improvement() -> None:
    # measured in the source project (see README, "Measured results"); not produced by this library
    kinds = ["Type A (3 on screen)", "Type B (31 on screen)", "Type C (17 on screen)"]
    stages = [("before", [42.1, 386.8, 465.1], LIGHT),
              ("facing + separation fixed", [14.8, 130.1, 228.1], GREY),
              ("+ position filter, foot lock", [1.0, 19.9, 16.2], ACCENT)]
    fig, ax = plt.subplots(figsize=(12, 5.6))
    h = 0.26
    y = np.arange(len(kinds))
    for k, (label, vals, color) in enumerate(stages):
        yy = y + (k - 1) * h
        ax.barh(yy, vals, height=h - 0.03, color=color, label=label, edgecolor=INK2 if color == LIGHT else color, lw=0.8)
        for v, yv in zip(vals, yy):
            ax.text(v * 1.08, yv, f"{v:.1f} m", va="center", fontsize=12, color=INK)
    ax.set_xscale("log")
    ax.set_xlim(0.5, 2500)
    ax.set_yticks(y, kinds)
    ax.invert_yaxis()
    ax.set_xlabel("total foot slide over 30 s, all instances of the type (m, log scale)")
    ax.set_title("Foot slide of three enemy character types walking in a game replay", loc="left", color=INK)
    ax.legend(frameon=False, loc="upper right", fontsize=12)
    ax.grid(axis="x", color=LIGHT, lw=1)
    ax.set_axisbelow(True)
    fig.tight_layout()
    save(fig, "improvement.png")


# ------------------------------------------------------------------------------------- tolerance
def tolerance() -> None:
    tols = np.linspace(0.004, 0.03, 27)
    fig, ax = plt.subplots(figsize=(12, 5))
    for label, clip, color in (("normal swing (8 cm lift)", synthetic.walk(), INK2),
                               ("low swing (skims at 1.8 cm before landing)", synthetic.walk(skim_height=0.018), ACCENT)):
        s = [audit(clip, replace(DEFAULT, contact_height_m=float(t)), only=["foot_slide"])["foot_slide_total"].value
             for t in tols]
        ax.plot(tols * 100, s, color=color, lw=2.2, label=label, marker="o", ms=5)
    ax.axvline(1.2, color=INK, lw=1, ls="--")
    ax.text(1.28, ax.get_ylim()[1] * 0.92, "default 1.2 cm", fontsize=12, color=INK)
    ax.axvline(2.5, color=INK2, lw=1, ls=":")
    ax.text(2.58, ax.get_ylim()[1] * 0.92, "2.5 cm", fontsize=12, color=INK2)
    ax.set_xlabel("contact height tolerance (cm)")
    ax.set_ylabel("measured slide (m)")
    ax.set_title("A loose contact test counts a swing foot as planted (synthetic walk, 1.8 s, both feet)",
                 loc="left", color=INK)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 0.88))
    ax.grid(axis="y", color=LIGHT)
    ax.set_axisbelow(True)
    fig.tight_layout()
    save(fig, "contact_tolerance.png")


if __name__ == "__main__":
    hero()
    paths()
    pipeline()
    improvement()
    tolerance()
