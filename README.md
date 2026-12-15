# Wrist Exoskeleton Assistance after Stroke: Optimal Control vs. Reinforcement Learning

Case study for **MDM2 – Assistive Robotics for Improvement of Life Quality**
(Software & Simulation track), Deggendorf Institute of Technology.
Team 7: Vedant Joshi, Navya Nagendra, Harshil Safi. Supervisor: Prof. Hamidreza Heidari.

> Status (P4, Dec 2026): Route A (OpenSim Moco on MoBL-ARMS) has answered K1–K3; Route B
> (reinforcement learning in MyoSuite) is trained and evaluated, with a first robustness test (K4
> preview). All numbers are in [results/SUMMARY.md](results/SUMMARY.md); the final K4 and the report
> follow at P5 (13 Jan 2027).

## Overview

After a stroke, weak wrist extensors make the wrist drop, so everyday tasks such as lifting a cup and
holding it level fail. This project uses musculoskeletal simulation to find how much wrist assistance a
weakened wrist needs, whether a passive spring is enough or a motor is required, and compares an
optimal-control plan with a learned feedback controller.

**Research question:** How weak can the wrist extensors get before a simulated arm can no longer lift
and hold a cup, and what is the minimum wrist assistance that restores it?

**The task:** the forearm is held palm down with the elbow at 90°; a 0.3 kg cup is held in the hand.
The wrist starts dropped at +30° (flexed) and must reach −15° (extended) in 0.7 s and hold there
until 1.0 s. Gravity pulls the hand and cup into flexion the whole time.

## Watch the simulations

Route A, OpenSim Moco on MoBL-ARMS (coarse mesh): the extensors at 8 % of normal strength with a
0.28 Nm wrist motor (K2) lift the 0.3 kg cup and hold it, with a hold error of 1.14° and a reserve
of 2.5 % of the gravity torque. Played 5× slower than real time. Click the picture for the full video.

[![MoBL-ARMS, extensors at 8 % with a 0.28 Nm wrist motor](results/videos/previews/mobl_k2_f08_motor028.gif)](results/videos/mobl_k2_f08_motor028.mp4)

Route B, MyoSuite hand (extensors at 8 %, wrist motor up to 1.5 Nm) with a 0.6 kg cup, twice the
cup the controllers were tuned and trained for. In this trial the fixed plan fails (hold error
31.6°), while PD feedback (0.8°) and the two learned PPO policies (1.2° and 1.8°) pass the 2° rule.

[![MyoSuite, four controllers with a 0.6 kg cup](results/videos/previews/myosuite_cup060_grid.gif)](results/videos/myosuite_cup060_grid.mp4)

K1 on MoBL-ARMS (coarse mesh): extensors at 11.75 % (left, hold error 1.04°, passes) and at 11.5 %
(right, 2.10°, fails). The two look almost the same; the threshold is decided by a small sag
during the hold.

[![MoBL-ARMS, K1 pass and fail side by side](results/videos/previews/mobl_k1_pass_vs_fail_side_by_side.gif)](results/videos/mobl_k1_pass_vs_fail_side_by_side.mp4)

All six videos (GitHub plays them when the file is opened):
[K1 pass and fail](results/videos/mobl_k1_pass_vs_fail_side_by_side.mp4),
[8 % with a 0.28 Nm motor](results/videos/mobl_k2_f08_motor028.mp4),
[MyoSuite, 0.6 kg cup](results/videos/myosuite_cup060_grid.mp4),
[MyoSuite, 4 N push](results/videos/myosuite_push4N_grid.mp4),
[MyoSuite, motor off](results/videos/routeB_motor_off.mp4),
[MyoSuite, trained policy with the 0.3 kg cup](results/videos/routeB_ppo_cup030.mp4).
They are renders of saved simulation results: the MoBL-ARMS videos are drawn from the Moco
solutions with `analysis/render_solution_video.py`, and the MyoSuite videos are rendered by MuJoCo.
Descriptions are in [results/README.md](results/README.md); the live viewers are in [demo/](demo/)
(see "Watching the simulations" below).

## Approach

| Route | Method | Tools |
| --- | --- | --- |
| A (primary) | Predictive cup lift-and-hold simulation; wrist-extensor strength reduced step by step; spring vs. ideal motor at the wrist, optimised for minimum muscle effort | OpenSim, Moco, MoBL-ARMS upper-limb model |
| B (secondary) | RL policy learns the cup task, guided by the Route A motion; robustness compared with a fixed plan and classical feedback | MuJoCo, MyoSuite (myoHand), Stable-Baselines3 (PPO) |

Route A uses **optimal control**: OpenSim Moco computes, in one optimisation over the whole
movement, the muscle commands that do the task with the least effort. This gives a plan, not a
controller that reacts to surprises. Route B uses **reinforcement learning**: a small neural network
(the policy) is trained by trial and error with PPO (Proximal Policy Optimization) to choose the
motor torque from the measured wrist angle at every 10 ms, so it can react to a heavier cup or a push.

Three models appear in this repository; every number below names its model:

- **MoBL-ARMS**: a published upper-limb model in OpenSim (Saul et al. 2015, McFarland et al. 2019),
  with the six wrist muscles ECRL, ECRB, ECU (extensors) and FCR, FCU, PL (flexors). Main Route A model.
- **Planar model**: a two-muscle wrist built in code (one lumped extensor, one lumped flexor), which
  solves in seconds instead of 18–28 minutes and is used for quick checks and sensitivity studies.
- **MyoSuite MyoHand**: the MuJoCo hand model of MyoSuite, turned palm down, with the same six wrist
  muscles and an ideal wrist motor. Route B model.

Moco solves the problem on a time grid ("mesh"): the **coarse mesh** has 30 intervals over the
1 s movement, the **refined mesh** 60. Refined results are more accurate; on MoBL-ARMS the sweeps
had to use the coarse mesh to stay practical.

## Measurable outcomes

- **K1** Extensor strength threshold (% of max. muscle force) where lifting and holding the cup fails
- **K2** Minimum wrist assist torque (Nm) that restores the task, and whether a spring is enough
- **K3** Wrist-muscle effort reduction (%) compared with no assistance
- **K4** Success rate (%) of the RL policy vs. the Moco plan with a heavier cup, pushes and fatigue

Terms used in the results:

- **Hold error:** the largest distance between the wrist angle and the target during the hold (the
  last 0.3 s).
- **Pass rules for the Moco results (K1, K2):** the solver converges; the **reserve actuator** (an
  ideal torque source on the wrist that the optimiser may use only at a very high cost) supplies at
  most 10 % of the peak gravity torque, so the muscles do the work; and the hold error is at most 2°.
- **Pass rule for the MyoSuite trials (K4):** the hold error is at most 2°, the same limit as K1.
  There is no solver and no reserve actuator in MyoSuite, so the hold error is the only test. The
  looser 5° rule first proposed in the methodology deck is also reported.
- **Fixed plan:** a precomputed motor torque replayed against time, without looking at the wrist.
- **PD:** classical proportional-derivative feedback on the angle error, plus a feedforward torque
  that holds the nominal hand and cup against gravity.
- **Muscle effort:** the integral over time of the summed squared muscle excitations.

## Main results

| Result | Value | Model and mesh |
| --- | --- | --- |
| Baseline, full strength | lifts and holds the cup; hold drift 0.11°, reserve 0.02 % of the gravity torque | MoBL-ARMS, refined |
| K1: task fails below | 11.5–11.75 % of unimpaired extensor strength | MoBL-ARMS, coarse |
| K1 (cross-check) | 10.62–10.75 % | planar, refined |
| K2 at 8 % strength | motor 0.28 Nm, or spring 0.33 Nm/rad (peak 0.52 Nm) | MoBL-ARMS, coarse |
| K2 at 5 % strength | motor 0.48 Nm, or spring 0.75 Nm/rad (peak 1.18 Nm) | MoBL-ARMS, coarse |
| K2: is a spring enough? | yes, but it needs 1.85–2.44× the motor's peak torque | MoBL-ARMS, coarse |
| K3 (0.75 Nm/rad spring) | muscle effort −65 % at full strength, −96 % at 30 % strength | MoBL-ARMS, coarse |
| Doubling the cup (0.3 → 0.6 kg) | K1 moves from about 10.7 % to about 13.1 %; motor at 8 % from 0.266 to 0.50 Nm | planar, refined |
| K4 preview: 0.6 kg cup | fixed plan fails (hold error 31.8°); PD (0.77°) and both PPO policies (1.41°, 1.54°) pass | MyoSuite |
| K4 preview: 4 N push in the hold | fixed plan fails (7.0°); PD (1.23°) and both PPO policies (1.67°, 1.05°) pass | MyoSuite |
| Where controllers break | PD passes the 2° rule up to a 0.9 kg cup, PPO only up to 0.6 kg | MyoSuite |
| Muscles + motor policy | 20 % lower motor peak torque than motor only (0.865 vs 1.075 Nm, 0.3 kg cup) | MyoSuite |

MyoSuite hold errors are means over 20 trials (PPO: also over 3 training seeds). Route B motor
torques are not comparable with K2 (lighter hand, joint damping, extensors not used by the motor-only
policy); see [results/SUMMARY.md](results/SUMMARY.md).

## Milestones

| Phase | Date | Deliverable | Status |
| --- | --- | --- | --- |
| P1 | 21 Oct 2026 | Proposal | done |
| P2 | 4 Nov 2026 | Literature map, method outline, baseline simulation, bibliography report | done |
| P3 | 18 Nov and 2 Dec 2026 | Methodology: K1 sweep, spring vs. motor (K2, K3) | done |
| P4 | 16 Dec 2026 | Demo, experiments and analysis: Route B, K4 preview | ready |
| P5 | 13 Jan 2027 | Final presentation and report: full K4 | open |

## Repository structure

```
wrist-exo-assist-sim/
├── documents/              P1 proposal and concept presentation, P2 report, literature review and
│                           presentation, P3 decks (Team7_P3_Presentation, methodology,
│                           technical_review), P4 deck (Team7_P4_Presentation)
├── env/                    environment files (OpenSim conda env, MyoSuite pip requirements)
├── models/                 MoBL-ARMS goes here (not in git, see models/README.md)
├── config/
│   ├── baseline.yaml       MoBL-ARMS: names, posture, cup, task, solver settings
│   └── planar.yaml         planar 2-muscle wrist model used for fast checks
├── route_a_moco/           Route A: model building, Moco solve, K1 sweep, K2/K3 study (README.md)
├── route_b_rl/             Route B: MyoSuite environment, PPO training, evaluation, demo steps (README.md)
├── analysis/               figures and videos made from saved results (README.md)
├── demo/                   live demo script, live MyoSuite window, OpenSim Creator set-up (README.md)
├── presentation/           scripts that build the P2 report and slides, speaker notes
├── results/                solutions, figures, summaries (README.md, SUMMARY.md)
│   ├── route_b/            Route B summaries, figures, training curves, trained policies
│   └── videos/             MoBL-ARMS and MyoSuite videos
└── tests/                  model-build tests
```

## Model

MoBL-ARMS (Saul et al. 2015, updated by McFarland et al. 2019) is on SimTK, project
[upexdyn](https://simtk.org/projects/upexdyn). We use `MOBL_ARMS_fixed_41.osim` from
`MobL_ARMS_OpenSim41_unimanual_tutorial.zip`. Downloading needs a free SimTK login, and the model is
not redistributed here. See [models/README.md](models/README.md) for where to put the files.
Everything else (the planar model, Route B, the saved results and videos) works without it.

## How to run

Tested on Ubuntu 22.04. Run everything from the repository root.

### Environments

OpenSim and MyoSuite live in separate environments:

```bash
conda env create -f env/environment-opensim.yml
conda create -n wrist-myosuite python=3.12 -y
conda run -n wrist-myosuite pip install -r env/requirements-myosuite.txt
```

### Route A: baseline on MoBL-ARMS

```bash
conda activate wrist-opensim
python route_a_moco/inspect_model.py      # results/model_inventory.md
python route_a_moco/build_model.py        # builds the processed model, prints gravity torque
python route_a_moco/solve_baseline.py     # results/baseline_solution.sto (about 45 min)
python route_a_moco/plot_results.py       # results/baseline_*.png
python analysis/render_baseline_video.py  # results/baseline_simulation.mp4 (needs models/Geometry)
pytest
```

`solve_baseline.py --torque-driven` replaces the muscles with an ideal wrist actuator.

K1 on MoBL-ARMS (about 8–17 min per level on the coarse mesh). Each level starts from the saved
solution at the nearest strength level, so the grid can be split over several processes. Run each
process from its own working directory, because Moco's stop file would otherwise be shared.

```bash
python route_a_moco/sweep_weakness.py --coarse-only --warm-start --max-iter 600 \
    --factors 1.0,0.5,0.3,0.2,0.15,0.12,0.1,0.08 --bisect 0
python route_a_moco/sweep_weakness.py --coarse-only --warm-start --max-iter 600 \
    --bisect-range 0.1,0.12 --bisect 3
python analysis/plot_k1.py --stamp "MoBL-ARMS | coarse mesh (30 intervals)"
```

K2/K3 on MoBL-ARMS (spring vs. motor) ran as one process per strength level and device, again each
in its own working directory, every solve starting from the 20 % K1 solution. Rows are appended to
`results/baseline_assist_runs.csv` as they finish, and K3 uses the largest K2 spring stiffness.

```bash
G=$PWD/results/baseline_k1_solutions/f0.2000.sto   # absolute: each run has its own working dir
python route_a_moco/assist_study.py --coarse-only --max-iter 600 --guess $G --weak 0.08 --devices motor
python route_a_moco/assist_study.py --coarse-only --max-iter 600 --guess $G --weak 0.08 --devices spring --steps 7
# same for --weak 0.05, then:
python route_a_moco/assist_study.py --coarse-only --max-iter 600 --guess $G --pass-levels 1.0 0.3 --k3-guess-own
python analysis/plot_assist.py --tag baseline --stamp "MoBL-ARMS | coarse mesh (30 intervals)"
```

### Route A: planar model

All scripts read `$WRIST_CONFIG`, so the same commands run on the planar model (seconds per solve):

```bash
export WRIST_CONFIG=config/planar.yaml
python route_a_moco/build_planar_model.py
python route_a_moco/solve_baseline.py --tag planar
python route_a_moco/plot_results.py --tag planar
python route_a_moco/sweep_weakness.py --tag planar                    # K1, about 10 min
python route_a_moco/assist_study.py --tag planar --weak 0.08 0.05 --pass-levels 1.0 0.3
python analysis/plot_k1.py --tag planar --stamp "Planar 2-muscle wrist model"
python analysis/plot_assist.py --tag planar --stamp "Planar 2-muscle wrist model"
```

Cup-mass study ([results/planar_cup_mass.md](results/planar_cup_mass.md)): copy `config/planar.yaml`,
set `cup: mass_kg` to 0.45 or 0.6 (and the label), and run with `$WRIST_RESULTS_DIR` pointing to a
new folder so the saved planar results are not overwritten, each step from its own working directory:

```bash
export WRIST_CONFIG=$PWD/my_planar_cup060.yaml WRIST_RESULTS_DIR=$PWD/results/tmp/planar_cup060
python route_a_moco/sweep_weakness.py --tag planar --factors 1.0,0.5,0.3,0.2,0.15,0.12,0.1,0.08,0.06 --bisect 6
python route_a_moco/assist_study.py --tag planar --weak 0.08 0.05 --unassisted \
    --motor-max 2.0 --spring-max 4.0 --steps 7
```

### Route B: training and evaluation

```bash
conda activate wrist-myosuite
export MUJOCO_GL=egl
python route_b_rl/smoke_test.py      # environment check: results/myosuite_smoke.md
python route_b_rl/check_gravity.py   # gravity torque on the MyoSuite wrist, palm up vs. palm down
```

PPO training, one run per seed (seeds 0, 1 and 2 were used), 2 million steps each, about
22 minutes per run on a laptop (Ryzen 5 4600H, 7 GB RAM). Motor only (the policy sets the
motor torque; the muscles stay at excitation 0.01):

```bash
python route_b_rl/train_ppo_motor.py --seed 0 --steps 2000000 --n-envs 4 --threads 2 \
    --eval-every 50000 --ckpt-every 100000 --out results/tmp/p4/ppo
```

Muscles + motor (the policy also sets the six muscle excitations, tracks the MoBL-ARMS Moco
motion and is penalised like Moco's effort goal):

```bash
python route_b_rl/train_ppo_motor.py --seed 0 --steps 2000000 --action muscles+motor \
    --reference results/baseline_solution.sto --effort moco --w-effort 0.5 --n-envs 4 --threads 2 \
    --eval-every 50000 --ckpt-every 100000 --out results/tmp/p4/ppo_muscles
```

Training runs the environments inside one process to save memory; it saves a checkpoint and stops
when less than 1.5 GB of memory is free (`--min-free-mb`), and continues from that checkpoint when
started again with the same arguments.

Evaluation (20 trials per controller and condition; writes the files in `results/route_b/`):

```bash
python route_b_rl/evaluate_motor.py --ppo-dir results/tmp/p4/ppo --seeds 0 1 2 \
    --cups 0.30 0.45 0.60 0.90 1.20 --pushes 4 8 12 16 --out results/tmp/p4/eval --video
python route_b_rl/evaluate_muscles.py --ppo-dir results/tmp/p4/ppo_muscles --seeds 0 1 2 \
    --motor-dir results/tmp/p4/ppo --motor-seeds 0 1 2 --out results/tmp/p4/eval
```

The six trained policies are in `results/route_b/policies/` (with their settings in
`training_runs.json`), so the evaluation and the demos can run without training. To use them with
the scripts above or the live demo, copy the motor-only policies into the training folder layout:

```bash
for s in 0 1 2; do
  mkdir -p results/tmp/p4/ppo/seed$s
  cp results/route_b/policies/motor_only_seed$s.zip results/tmp/p4/ppo/seed$s/final_model.zip
done
```

### Live demo

```bash
bash demo/live_demo.sh          # ten steps, each waits for Enter
bash demo/live_demo.sh 8        # start at step 8
NOSHOW=1 bash demo/live_demo.sh # do not open videos and figures
```

The steps run the tests, build and solve the models, show the saved MoBL-ARMS results and run the
MyoSuite controllers (list in [demo/README.md](demo/README.md)); about 1.5 minutes of computing on
the laptop (86 s for all ten steps in a test run).
Outputs go to `/tmp/wrist_demo`, so `results/` is not changed. Steps 1 and 2 need MoBL-ARMS in
`models/`; steps 9 and 10 need a trained motor-only policy in `results/tmp/p4/ppo` (copy command
above). The interpreters default to `~/miniforge3/envs/<env>/bin/python`; set `PO` (OpenSim) and
`PM` (MyoSuite) to use others.

### Watching the simulations

Live MyoSuite window, the four controllers one after another at 1/5 speed (about 38 s):

```bash
python demo/live_myosuite.py --cup 0.6            # 0.6 kg cup
python demo/live_myosuite.py --cup 0.3 --push 4   # 0.3 kg cup and a 4 N push in the hold
```

MoBL-ARMS solutions in [OpenSim Creator](https://github.com/ComputationalBiomechanicsLab/opensim-creator/releases)
(a free viewer for OpenSim models; version 0.9.0 was used): prepare a folder with a display copy of
the model and four solutions, then open the model in OpenSim Creator and load a `.sto` file as a motion.

```bash
python demo/prepare_opensim_view.py --check   # wrist-opensim env -> results/tmp/opensim_view/
```

The display copy is raised by 0.5 m so that the arm is drawn above the viewer's floor; `--check`
confirms that joint angles, muscle lengths and the wrist gravity torque are unchanged.

Recorded videos are in [results/videos/](results/videos/) (described in
[results/README.md](results/README.md)): the MoBL-ARMS K1 pass and fail side by side, 8 % strength
with a 0.28 Nm motor, the MyoSuite controllers with a 0.6 kg cup and with a 4 N push, the wrist
dropping without help, and the trained policy holding the cup.

### P2 report and slides

```bash
node presentation/build_p2_report.js   # documents/Team7_P2_Report.docx (needs the docx npm package)
node presentation/build_p2_litreview.js # documents/Team7_P2_Literature_Review.docx (needs the docx npm package)
node presentation/build_p2_deck.js     # documents/Team7_P2_Presentation.pptx (needs pptxgenjs)
```

PDF versions are exported with LibreOffice (`soffice --headless --convert-to pdf`).

## Limitations

- All MoBL-ARMS K1–K3 numbers are coarse-mesh results (30 intervals); refining near the K1
  threshold did not converge. K2 uses one spring rest angle (−60°) and one motor effort weight.
- Wrist deviation is braced at 0° and the finger muscles are left out (assumed busy gripping).
- The hold is shaped by a tracking term, so the kinematics are partly prescribed.
- Route B uses a different model (MyoSuite), so its motor torques are not comparable with K2; it
  compares controllers within one model. The cup is fixed to the hand and cannot be dropped.
- The Route B trials of one condition are nearly identical (deterministic controllers, only the
  start angle and push time vary), so pass rates are close to 0 or 1. Fatigue and a Moco plan
  re-solved for the disturbance are not tested yet (P5).
- One generic adult model and one 1 s task, simulation only: the results are relative comparisons,
  not clinical predictions.
