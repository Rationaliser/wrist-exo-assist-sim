# demo: live demonstration and viewers

| File | What it does | Environment |
|---|---|---|
| `live_demo.sh` | Ten-step live demo of the whole pipeline, about 1.5 minutes of computing on the laptop (86 s for all ten steps in a test run). Each step waits for Enter so it can be explained while it runs. New outputs go to `/tmp/wrist_demo` (change with `OUT=...`); the saved results in `results/` are not overwritten. | both (paths in `PO`, `PM`) |
| `live_myosuite.py` | Opens a MuJoCo window and plays the four Route B controllers one after another at 1/5 speed (fixed plan, PD, PPO motor only, PPO muscles + motor), with a heavier cup or a push. Prints the hold error and pass/fail of each. | wrist-myosuite |
| `prepare_opensim_view.py` | Writes `results/tmp/opensim_view/` for watching the MoBL-ARMS solutions in OpenSim Creator: a display copy of the task model raised 0.5 m above the viewer's floor, a link to the bone meshes, and four solutions with clear names. `--check` confirms that the display copy gives the same joint angles, muscle lengths and gravity torque as the original. | wrist-opensim |

## Live demo steps

```bash
bash demo/live_demo.sh        # all steps
bash demo/live_demo.sh 8      # start at step 8
NOSHOW=1 bash demo/live_demo.sh   # do not open the videos and figures
```

1. Unit tests of the model build (MoBL-ARMS config).
2. Build the MoBL-ARMS task model and print the gravity torque at start and target.
3. Build and solve the planar model (about 20 s).
4. K1 on the planar model: three strength levels with the pass/fail rules (about 35 s).
5. K2 on the planar model: motor and spring at 8 % strength (about 25 s).
6. MoBL-ARMS results computed beforehand: baseline video, K1 sweep table, K2/K3.
7. MyoSuite environment check (200 random steps).
8. MyoSuite hand palm down, extensors at 8 %, motor off: the wrist drops.
9. Trained PPO policy drives the wrist motor with the 0.3 kg cup.
10. 0.6 kg cup and a 4 N push: fixed plan against PPO and PD.

Steps 1 and 2 need MoBL-ARMS in `models/` (SimTK licence, not in git). Steps 9 and 10 need a
trained motor-only policy in `results/tmp/p4/ppo/seed<k>/final_model.zip`; copy it from
`results/route_b/policies/` as described in `results/route_b/README.md`. The interpreters default to
`~/miniforge3/envs/wrist-opensim/bin/python` and `~/miniforge3/envs/wrist-myosuite/bin/python`;
set `PO` and `PM` to use others.

## Watching the simulations

```bash
python demo/live_myosuite.py --cup 0.6            # wrist-myosuite env; about 38 s
python demo/live_myosuite.py --cup 0.3 --push 4
python demo/prepare_opensim_view.py --check        # wrist-opensim env
```

For OpenSim Creator (https://github.com/ComputationalBiomechanicsLab/opensim-creator/releases),
open `results/tmp/opensim_view/task_model_display.osim` and load one of the `.sto` files in the
same folder as a motion. Recorded videos are in `results/videos/`.
