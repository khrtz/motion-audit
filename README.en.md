<h1 align="center">motion-audit</h1>

<h3 align="center">Numeric quality checks for character animation clips: foot slide, foot speed, loop seams, knee and twist flips.</h3>

<p align="center">
  <a href="README.md">日本語</a> ・ English
</p>

<p align="center">
  <img alt="license MIT" src="https://img.shields.io/badge/license-MIT-f47230?style=flat-square">
  <img alt="Python 3.10 to 3.13" src="https://img.shields.io/badge/python-3.10%E2%80%933.13-666666?style=flat-square">
  <img alt="depends on numpy only" src="https://img.shields.io/badge/deps-numpy%20only-666666?style=flat-square">
</p>

<p align="center">
  <img src="docs/images/hero.png" alt="Left: a clean synthetic walk, the toe stays still while planted. Right: the same walk with planted feet drifting at 30 % of the travel speed; the ground speed while planted is filled in orange and the check fails." width="900">
</p>

**motion-audit** reads joint positions over time (from BVH, glTF / GLB, or your own arrays) and
reports, per check, a value, its limit and PASS / FAIL. It finds the problems you otherwise find
by staring at a video: feet that slide on the ground, a stride that does not match the speed the
game moves the character at, a body walking in one direction while it travels in another, loops
that do not close, joints below the floor, knees that bend backwards or flip, and arm twists that
turn over in one frame.

It depends on numpy only and runs anywhere Python runs (no Blender, no engine).

## What it solves

You can see foot sliding in a video, but not what causes it or whether a fix helped. In the game
project this library comes from, the first guess for the sliding enemies ("they attack while
moving") was wrong. Measuring the planted foot's ground travel every frame and ranking the causes
showed the real ones (characters facing away from their travel, a display push-apart moving
standing figures, quantised positions). Two rounds of fixes then cut the totals by a factor of 19
to 42.

| | eyeballing a video | foot locking / IK in the engine or DCC | motion-audit |
|---|---|---|---|
| says *how much* | no | no (it hides the slide) | metres, ratios, frames, with a limit |
| says *why* | guesses | no | splits slide into a speed part and a heading part; per-stance speed ratio |
| in-place clips the game moves | hard | n/a | judged in the world as shown (`root_velocity`) |
| export contract | no | no | loop seam, floor penetration, stance speed vs. game speed, clip lengths of variants |
| pose glitches | if you catch the frame | can cause them | knee reversal, knee flip, twist flip per frame |

## Install

```bash
pip install git+https://github.com/khrtz/motion-audit
```

The CLI and the BVH / glTF readers need only numpy. `pip install "motion-audit[figures] @ git+https://github.com/khrtz/motion-audit"` adds matplotlib for `scripts/make_figures.py`.

## Usage

```python
from motion_audit import audit, synthetic

clip = synthetic.walk(slide=0.3)            # analytic walk whose planted feet drift
report = audit(clip, expected_speed=1.2)    # the game moves this character at 1.2 m/s
print(report.passed)                        # False
print(report["foot_speed_ratio"].detail["mean_ratio"])   # 1.43 (= 1 / 0.7)
print(report.to_markdown())
```

```
| check | value | limit | result |
|---|---:|---|---|
| foot_slide_total | 0.788 m |  | info |
| foot_slide_moving | 0.3 x travel speed | <= 0.1 | FAIL |
| foot_slide_standing | no planted foot while the root stands | <= 0.03 | skipped |
| foot_speed_ratio | 0 of stance time | >= 0.95 of stance time in 0.9-1.1 | FAIL |
| slide_heading_share | 0 of slide |  | info |
| stance_speed_spread | 0.054 x mean | <= 0.25 | PASS |
| speed_match | 0.298 relative error | <= 0.1 | FAIL |
| loop_seam | 0 mm | <= 2 | PASS |
| floor_penetration | 0 mm | <= 5 | PASS |
| knee_reversal | 0 frames | 0 | PASS |
| knee_flip | 0 steps | 0 | PASS |
| twist_flip | 7.499 deg/frame | <= 90 | PASS |
| joint_rom | 0 frames | 0 (knee <= 160 deg, elbow <= 160 deg) | PASS |
```

Files and your own arrays:

```python
from motion_audit import Clip, audit, load

clip = load("walk.bvh", loop=True)                       # units guessed (cm or m), Y up
clip = load("hero.glb", animation="Run", fps=30,          # one glTF animation, sampled at 30 fps
            loop=True, root_velocity=[0, 0, 3.2])         # in-place clip the game moves at 3.2 m/s along +Z
clip = Clip(positions, joint_names, fps=60, up="z",      # (frames, joints, 3) in metres
            skeleton={"hips": "root", "knee_l": "LKnee", "ankle_l": "LAnk", "toe_l": "LToe"})
print(audit(clip).to_markdown(details=True))
```

Command line (exit status 1 when a gate fails):

```bash
motion-audit walk.bvh --loop --expect-speed 1.2
motion-audit hero.glb --animation Run --root-velocity 0,0,3.2 --json
```

## API

| name | what it is |
|---|---|
| `Clip(positions, joint_names, fps, skeleton="auto", rotations=None, parents=None, up="y", loop=False, loop_closed=True, root_velocity=None, floor_height=0.0, ground_offset={}, name="clip")` | The input. `positions` are world joint positions `(frames, joints, 3)` in metres. `rotations` (world, `(frames, joints, 3, 3)`) are needed only for `twist_flip`. `root_velocity` marks an in-place clip and gives the velocity the game moves it at. `ground_offset` is the distance from a joint down to the sole (`{"toe_l": 0.02}`). |
| `audit(clip, thresholds=DEFAULT, expected_speed=None, only=None) -> Report` | Runs every check (or the groups in `only`). |
| `Report` | `.passed`, `.failures`, `report["name"]`, `.to_markdown(details=False)`, `.to_dict()`, `.to_json()`. |
| `Check` | `name`, `value`, `unit`, `limit`, `passed` (True / False, None for info), `skipped` (reason), `detail` (dict). |
| `Thresholds`, `DEFAULT` | Every limit as a named field. Sources: [docs/thresholds.md](docs/thresholds.md). |
| `check_variant(base, variant)` | Clip sets (`{name: Clip}`): same names, lengths within 0.02 s, same loop flags. |
| `rom.peak_to_peak(clip)`, `rom.compare(a, b)` | Range of motion per joint, and the ratio between a reworked clip and its source. |
| `load`, `load_bvh`, `load_gltf`, `loaders.animation_names` | Readers. BVH: own parser and FK, End Sites kept as `<parent>_End`. glTF / GLB: LINEAR, STEP and CUBICSPLINE keys, FK over the whole node tree, the joints of the first skin. |
| `skeletons.MIXAMO`, `skeletons.UAL`, `skeletons.resolve` | Role maps. `"auto"` picks the naming that matches the most roles; `mixamorig:` style prefixes are ignored. |
| `synthetic.walk(...)`, `synthetic.stand(...)` | Analytic clips with one switch per fault (used by the tests and figures). |

Roles: `hips`, `hip_l/r`, `knee_l/r`, `ankle_l/r`, `toe_l/r` (the ball of the foot), `shoulder_l/r`,
`elbow_l/r`, `wrist_l/r`. A check whose roles are missing is reported as skipped, not failed.

## How the checks work

<p align="center">
  <img src="docs/images/pipeline.png" alt="Clip and loaders feed a per-frame-step stage (contact test, foot, root and relative velocities) and a pose-geometry stage; both feed a report of eleven checks with their default limits." width="900">
</p>

Feet are judged per frame step (sample i to i + 1):

- **Planted**: the contact point (toe joint, else ankle) is within 1.2 cm of its resting height in
  both samples. The resting height is `floor + ground_offset` when given, else the 2nd percentile
  of the point's height.
- **Velocities**: `v_foot` is the contact point's horizontal velocity in the world as shown (for an
  in-place clip, the clip's motion plus `root_velocity`). `v_root` is the hips' horizontal velocity,
  or `root_velocity`. `v_rel = v_foot - v_root` is what the clip itself does to the foot.
- **Slide** is `|v_foot| dt` summed over planted steps: the ground under a planted foot does not
  move. `foot_slide_moving` scores its 95th percentile against the travel speed;
  `foot_slide_standing` its maximum while the root stands.
- **Foot speed ratio**, per stance (a run of planted steps while the root travels): root travel
  over the foot's travel relative to the root. 1 means the clip sweeps the foot back exactly as
  fast as the ground goes by.
- **Speed part vs. heading part**: per step the speed part is `||v_root| - |v_rel||`, the rest of
  the slide is the heading part (the stride points another way than the travel). A body turned
  40 degrees from its travel has a ratio of exactly 1 and still slides: the heading share shows it.

<p align="center">
  <img src="docs/images/foot_paths.png" alt="Toe paths from above for three synthetic walks: clean (planted samples stack on one spot), planted feet drifting 30 % (planted samples smear along the travel), and a body turned 40 degrees (planted samples smear sideways)." width="900">
</p>

Pose checks:

- **Knee reversal**: the knee's bend direction (its offset from the hip-ankle line) points behind
  the foot's forward direction while the knee is bent more than 10 degrees.
- **Knee flip**: that bend direction turns more than 90 degrees between two frames.
- **Twist flip**: any joint's world rotation changes by more than 90 degrees between two frames;
  with `parents`, the detail splits out the twist about the bone.
- **Loop seam**: joint mismatch between the last and the first sample (hips travel removed). For
  loops whose last sample does not repeat the first, the step across the wrap is compared with the
  clip's own steps.
- **Floor penetration**: the lowest joint minus its `ground_offset`, below `floor_height`.
- **Joint ROM**: knee and elbow flexion against a limit.

## Measured results

### In a game: three enemy character types

These numbers were measured in the game project this library was extracted from, by the replay
probe whose contact rule and slide, ratio and heading formulas this library reimplements. They were
not re-measured with this package (the game and its data are not public).

Conditions: the game's recorded replay, 30 s window, headless engine at a fixed 30 fps, every
figure on screen logged per frame (type A: 3 figures, type B: 31, type C: 17), planted = the lower
toe joint within 1.2 cm of its standing height in both frames, slide = its horizontal world travel.

<p align="center">
  <img src="docs/images/improvement.png" alt="Horizontal bars on a log scale: total foot slide per character type before fixes, after fixing facing and separation, and after adding a position filter and a foot lock." width="900">
</p>

| | slide total (m) | stance time with foot speed ratio in 0.9 to 1.1 | walking time with the stride within 30 deg of the travel |
|---|---|---|---|
| type A (3) | 42.1 → 14.8 → 1.0 | 60 → 80 → 93 % | 31 → 94 % |
| type B (31) | 386.8 → 130.1 → 19.9 | 8 → 80 → 95 % | 18 → 90 % |
| type C (17) | 465.1 → 228.1 → 16.2 | 10 → 28 → 77 % | 10 → 66 % |

Stages: before; after turning the figures to face their travel and making the display push-apart
continuous; after adding a display position filter and a foot lock (two-bone IK pinning the toe
joint). The stride alignment was logged for the first two stages only.

Cause ranking before the fixes, heading part of the slide (the share `slide_heading_share`
reports): type A 17.65 of 42.08 m (42 %), type B 220.72 of 386.75 m (57 %), type C 100.14 of
465.08 m (22 %).

### Synthetic clips: what each check catches

From `python scripts/synthetic_table.py` (analytic walk: 30 fps, 1.2 m/s, 0.9 s stride, 1.8 s,
`expected_speed=1.2`):

| clip | check aimed at | value | result | gates that fail |
|---|---|---:|---|---|
| clean walk, root motion in the clip | all | | PASS | none |
| clean walk, in place + game velocity | all | | PASS | none |
| planted feet drift 5 % of speed | foot_speed_ratio | mean_ratio 1.059 | PASS | none |
| planted feet drift 30 % of speed | foot_slide_moving | 0.3 x travel speed | FAIL | foot_slide_moving, foot_speed_ratio, speed_match |
| body turned 40° from travel | slide_heading_share | 0.99 of slide | info | foot_slide_moving |
| loop does not close (hand 10 mm) | loop_seam | 10 mm | FAIL | loop_seam |
| figure sunk 10 mm | floor_penetration | 10 mm | FAIL | foot_slide_moving, stance_speed_spread, floor_penetration |
| left knee bent backwards, 4 frames | knee_reversal | 4 frames | FAIL | knee_reversal, knee_flip |
| left arm twisted 150°, 3 frames | twist_flip | 150.0 deg/frame | FAIL | twist_flip |
| standing, foot creeps 0.05 m/s | foot_slide_standing | 0.05 m/s | FAIL | foot_slide_standing |

A 5 % drift stays inside the 0.9 to 1.1 band and passes by design; the ratio's mean (1.06) and the
slide total still show it. Sinking the figure also makes the swing foot count as planted near the
ground, so the slide gates fail with it.

## Design decisions and what was dropped

- **1.2 cm, not 2.5 cm.** The first contact test used 2.5 cm. One type's run carries the swing foot
  within 2.5 cm of the ground just before it lands; the loose test counted that as planted and
  the type's slide came out at 773 m instead of 386.8 m (types A and C: 46.9 and 510 m instead of
  42.1 and 465.1 m). The same effect on a synthetic low swing:

  <p align="center"><img src="docs/images/contact_tolerance.png" alt="Measured slide against the contact tolerance for a normal and a low synthetic swing: flat up to 1.6 cm, then rising steeply for the low swing." width="820"></p>

- **The toe, not the ankle, is the contact point.** Pinning the ankle let the toes swing round it
  when a figure turned; moving the pinned point to the toe joint cut type C's slide from 89 to 69 m.
- **Judge the world as shown.** Clips are often in place and moved by the game. Measuring in clip
  space misses everything the game adds (facing, push-apart, speed), which is where most of the
  slide was.
- **Per stance, not per frame.** The foot speed ratio per frame is noisy (the root's speed varies
  within a step). The project scored it per stance, and so does this library.
- **Matching the mean speed is not enough.** Scaling one type's run clip speed by hand (2.24 to
  2.02 m/s) matched the average per step but drifted more in mid-stance; it was dropped. Hence
  `stance_speed_spread` next to `speed_match`.
- **Twist flips from rotations, not positions.** Positions cannot show a bone turning about its own
  length; the twist check needs rotations and is skipped without them.
- **Left out:** the project's Blender-based review renders and its motion authoring language; the
  engine-side probe (replaced by `root_velocity` and the readers).

## Limitations

- The checks test whether a clip keeps its contracts (feet planted, loops closed, speeds matched),
  not whether the motion looks good. That still needs eyes.
- The thresholds come from one project at 30 fps. Per-frame limits (`twist_flip_deg`,
  `knee_flip_deg`) are frame-rate dependent for ordinary fast motion at low rates.
- The floor is a horizontal plane at `floor_height`; slopes, stairs and uneven ground are not
  handled. Contact is by height only (no velocity test).
- Without `ground_offset`, the resting height is the 2nd percentile of the contact point's height,
  which assumes the foot touches the ground at some point in the clip.
- Floor penetration is tested on joints, not on the mesh.
- ROM covers knee and elbow flexion only; `rom.peak_to_peak` gives ranges without limits.
- glTF: sparse accessors, morph targets and KHR extensions are not read. BVH: units are guessed
  (cm when the figure is taller than 10 units, else m); pass `scale` for anything else. FBX is not
  read.

## Tests

```bash
pip install -e ".[test]"
pytest
```

The tests build analytic clips (clean, sliding, turned, unclosed loop, sunk, reversed knee,
twisted arm, creeping stance, low swing) and check that each check catches its fault and that the
clean clips pass. The BVH and glTF readers are tested on hand-built files and on a round trip.

## License

MIT (see [LICENSE](LICENSE)).

| dependency | used for | license |
|---|---|---|
| numpy | everything | BSD-3-Clause |
| matplotlib (optional, `[figures]`) | `scripts/make_figures.py` | Matplotlib license (PSF-based) |
| pytest (optional, `[test]`) | tests | MIT |

No models and no third-party motion data are included. Every figure is drawn from synthetic clips
made by `motion_audit.synthetic`, except the bar chart, which plots the measured totals quoted
above.
