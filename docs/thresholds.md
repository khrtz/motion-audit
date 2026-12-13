# Default thresholds and where they come from

All defaults live in `motion_audit.Thresholds` (a frozen dataclass). Change one with
`dataclasses.replace(motion_audit.DEFAULT, contact_height_m=0.02)`.

The values come from one game project: three enemy character types walking in a recorded game
replay (measured with a headless engine at a fixed 30 fps), the export checks that clip files had
to pass before they went into the game, and the fixes made to that game's animation. Where a value
is not backed by a measurement it says so.

| field | default | source |
|---|---|---|
| `contact_height_m` | 0.012 m | Measured. With 2.5 cm the slide totals of the three types were 46.9 / 773 / 510 m; with 1.2 cm, 42.1 / 386.8 / 465.1 m. One type's run carries the swing foot within 2.5 cm of the ground just before it lands, and the loose test counted that swing as planted (half of that type's "slide"). 1.2 cm was then kept for every before/after comparison. |
| `moving_speed_mps` | 0.3 m/s | The replay probe's cut between "travelling" and "standing". |
| `slide_p95_ratio_max` | 0.10 | The project's acceptance target for a character's legs in play: planted-foot ground speed, 95th percentile, at most 10 % of the travel speed. (A player character measured 0.21 to 0.27 against it; the target was not met there.) |
| `standing_drift_mps_max` | 0.03 m/s | Export check for idle clips: planted feet move at most 1.0 mm per frame at 30 fps. |
| `foot_speed_ratio_band` | 0.9 to 1.1 | The project's target band for root travel over planted-foot travel relative to the root. |
| `foot_speed_ratio_time_min` | 0.95 | The project's target: 95 % of stance time inside the band. Measured share after the first fix: 80 / 80 / 28 %; after adding a foot lock: 93 / 95 / 77 %. |
| `min_stance_s` | 0.05 s | Same as the replay probe: shorter stances are not scored. |
| `stride_alignment_deg` | 30 deg | The replay probe's "stride points along the travel" test (informational). Share of walking time within 30 deg: 31 / 18 / 10 % before, 94 / 90 / 66 % after turning the figures to face their travel. |
| `stance_speed_spread_max` | 0.25 | Export check: the planted foot of a run or walk clip sweeps back at a steady speed, every frame step within 25 % of the mean. |
| `speed_match_tol` | 0.10 | Export check: the clip's stance speed within 10 % of the speed the game moves the character at. |
| `loop_seam_mm_max` | 2.0 mm | Export check: every joint within 2.0 mm between the first and last frame of a loop. |
| `floor_penetration_mm_max` | 5.0 mm | Export check: the body mesh at most 5 mm below the floor. Here it is applied to joints minus their `ground_offset`, because the library does not see meshes. |
| `knee_min_flexion_deg` | 10 deg | Not measured: a guard. Below this bend the knee's direction is noise. |
| `knee_flip_deg` | 90 deg per frame | Not measured: half a turn. The incident it targets: a two-bone IK on a nearly straight leg lost its knee direction and the knee jumped 0.5 to 0.67 m in one frame at 60 fps (5.5 times the clip's own largest per-frame knee move). Biasing the pole to the front by 0.15 of the shin length fixed it. |
| `twist_flip_deg` | 90 deg per frame | Measured incident: a two-bone IK carried a hand from hanging to overhead with the shortest rotation, and the upper arm and forearm turned 99 to 152 deg in one frame (30 fps). After the fix (swing the upper arm first, then IK) the largest per-frame rotation was 10 to 12 deg. The synthetic clean walk peaks at 10.5 deg. 90 sits between. |
| `knee_flexion_max_deg`, `elbow_flexion_max_deg` | 160 deg | Not from the project: a coarse anatomical bound. Set it per rig and per clip type (a deep kneel can pass 150 deg). |
| `duration_tol_s` | 0.02 s | Export check: clip lengths within 0.02 s of the expected ones. |

## Contact rule details

- The contact point is the toe (ball) joint when the skeleton has one, else the ankle. In the
  project, pinning the ankle instead of the ball let the toes swing round the ankle when a figure
  turned; switching the pinned point to the ball cut one type's slide from 89 to 69 m.
- The resting height is `floor_height + ground_offset[joint]` when you give the offset, else the
  2nd percentile of the point's height over the clip (the project's leg logs used the same
  percentile for "lowest height").
- A step counts as planted when the point is within `contact_height_m` of its resting height in
  both samples. Both feet can be planted at once (double support); each counts.

## Per-frame thresholds and frame rate

`twist_flip_deg` and `knee_flip_deg` are per frame. A flip is a jump between two IK solutions, so it
stays the same size at any frame rate, while ordinary motion per frame halves when the rate
doubles. At very low rates (under about 15 fps) fast swings can pass 90 deg per frame on their own.
