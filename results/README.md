# results: what each file is

Every number in this folder comes from one of three models. The tag in the file name says which:

- `baseline_*`: **MoBL-ARMS** upper-limb model (OpenSim 4.6, Moco). The baseline solution is on the
  refined mesh (60 intervals); every K1, K2 and K3 solve is on the coarse mesh (30 intervals).
- `planar_*`: the **planar two-muscle wrist model** (OpenSim 4.6, Moco), on the refined mesh
  (60 intervals) except two unassisted solves at 4 % and 5 % strength that stopped on the coarse
  mesh at the iteration limit (column `mesh_intervals` in the CSV files).
- `route_b/` and `myosuite_*`: the **MyoSuite MyoHand** in MuJoCo (Route B, no mesh: a physics
  simulation with a 2 ms time step and a 10 ms control period).

`SUMMARY.md` gives all numbers with their settings and solver failures; start there.

## Route A, MoBL-ARMS

| File | Content |
|---|---|
| `model_inventory.md` | Coordinates, muscles and bodies of `MOBL_ARMS_fixed_41.osim`, read from the model. |
| `baseline_solution.sto` | Baseline solution, full strength, refined mesh: wrist angle and speed, muscle activations and excitations against time. |
| `baseline_report.json` | Solver status, iterations, time, hold drift, reserve and gravity torque of the baseline solves. |
| `baseline_gravity_torque.csv` | Gravity torque at the wrist along the baseline motion. |
| `baseline_wrist_angle.png`, `baseline_activations.png`, `baseline_reserve_torque.png`, `baseline_mean_activation.png` | Baseline figures. |
| `baseline_simulation.mp4` | Video of the baseline solution (bones, cup, muscle paths, angle and activations). |
| `baseline_k1_sweep.csv`, `baseline_k1_summary.json`, `baseline_k1_sweep.png`, `baseline_k1_solutions/` | K1 weakness sweep (coarse mesh): one row and one solution per strength level, the threshold, the figure. Solution files are named by strength factor, e.g. `f0.1175.sto` = 11.75 %. |
| `baseline_assist_runs.csv`, `baseline_assist_summary.json`, `baseline_assist.png`, `baseline_assist_solutions/` | K2/K3 spring vs. motor study (coarse mesh). Solution files are named by device, strength and device value, e.g. `motor_f0.0800_v0.2812.sto` = 8 % strength with a 0.2812 Nm motor. |
| `mobl_arms_model.png` | Figure of the full model and the wrist close-up used in the task. |

## Route A, planar model

| File | Content |
|---|---|
| `planar_model_inventory.md`, `planar_model_schematic.png` | The planar model's coordinates, muscles and bodies, and a sketch. |
| `planar_solution.sto`, `planar_report.json`, `planar_gravity_torque.csv`, `planar_*.png` | Planar baseline, the same outputs as for MoBL-ARMS. |
| `planar_k1_sweep.csv`, `planar_k1_summary.json`, `planar_k1_sweep.png` | K1 on the planar model. |
| `planar_assist_runs.csv`, `planar_assist_summary.json`, `planar_assist.png` | K2/K3 on the planar model. |
| `planar_cup_mass.md` | K1 and K2 with a 0.3, 0.45 and 0.6 kg cup (refined mesh), with the solver failures. |

## Route B, MyoSuite

| File | Content |
|---|---|
| `myosuite_smoke.md`, `myosuite_frames/` | Environment check: 200 random steps in `myoHandObjHoldFixed-v0`, available wrist joints and muscles, four rendered frames. |
| `route_b/` | Evaluation summaries, figures, training curves and the six trained PPO policies; see `route_b/README.md`. |

## Other figures

| File | Content |
|---|---|
| `pipeline_diagram.png` | Method overview (Route A and Route B). |
| `comparison_concept.png` | Why optimal control and reinforcement learning are compared. |

## Videos (`videos/`)

| File | Model | Content |
|---|---|---|
| `mobl_k1_pass_vs_fail_side_by_side.mp4` | MoBL-ARMS, coarse mesh | Extensors at 11.75 % (passes, hold error 1.04 degrees) next to 11.5 % (fails, 2.10 degrees). The two look almost the same: K1 is decided by a small sag during the hold. |
| `mobl_k2_f08_motor028.mp4` | MoBL-ARMS, coarse mesh | Extensors at 8 % with a 0.28 Nm wrist motor (K2): the task succeeds. |
| `myosuite_cup060_grid.mp4` | MyoSuite | 2x2 grid with a 0.6 kg cup: fixed plan, PD, PPO motor only, PPO muscles + motor. |
| `myosuite_push4N_grid.mp4` | MyoSuite | The same four controllers with a 0.3 kg cup and a 4 N push during the hold. |
| `routeB_motor_off.mp4` | MyoSuite | Extensors at 8 % without the motor: the wrist drops (live demo step 8). |
| `routeB_ppo_cup030.mp4` | MyoSuite | The trained motor-only policy lifts and holds the 0.3 kg cup (live demo step 9). |

The MoBL-ARMS videos replay saved solutions (`analysis/render_solution_video.py`); the side-by-side
video joins the two K1 videos with ffmpeg (`hstack`, each scaled to 960x540). The MyoSuite grids
come from `analysis/render_myosuite_grid.py` and the two `routeB_*` videos from
`route_b_rl/demo_route_b.py` (`drop` and `policy`). All are shown at 5x slow motion.

`videos/previews/` holds GIF versions of three of the videos (`mobl_k2_f08_motor028.gif`,
`mobl_k1_pass_vs_fail_side_by_side.gif`, `myosuite_cup060_grid.gif`), because GitHub shows a GIF
inside the README but does not play an mp4 there. They were made from the mp4 files with ffmpeg at
10 frames per second and a width of 800, 960 and 640 pixels:

```bash
ffmpeg -y -i IN.mp4 -vf "fps=10,scale=W:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" -loop 0 OUT.gif
```

Files not in git: `*_processed.osim` (built from MoBL-ARMS, which may not be redistributed) and
`tmp/` (training runs, checks and scratch output).
