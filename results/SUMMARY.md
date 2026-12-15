# Simulation results summary

3 November 2026, K1 on MoBL-ARMS added 17 November 2026, K2/K3 on MoBL-ARMS added 1 December 2026,
Route B (MyoSuite) and the planar cup-mass study added 15 December 2026

The Route A baseline runs on the MoBL-ARMS upper-limb model. The wrist lifts a 0.3 kg cup from a
dropped position and holds it level, and the six wrist muscles do all of the work (the penalised
reserve actuator stays at 0.02 % of the gravity torque).

A planar two-muscle wrist model is kept next to MoBL-ARMS. It reproduces the MoBL-ARMS baseline
closely and solves in seconds instead of about 45 minutes, so the first K1–K3 studies were run on
it. K1, K2 and K3 have since been repeated on MoBL-ARMS (below).

## Setup

- OpenSim 4.6 with Moco (conda env `wrist-opensim`, Python 3.12).
- MyoSuite 3.0.0, MuJoCo 3.17 and Stable-Baselines3 2.9.2 (env `wrist-myosuite`, Python 3.12).
- Model: `MOBL_ARMS_fixed_41.osim` from SimTK project upexdyn (torso fixed, Millard muscles matched
  to the Schutte curves). Cite Saul et al. (2015) as modified by McFarland et al. (2019). The model
  is not in git; see `models/README.md`.

## Model preparation

Names were read from the model (`model_inventory.md`): wrist flexion `flexion` (+ = flexion),
deviation `deviation` (+ = ulnar), forearm rotation `pro_sup` (+90° = pronated), hand body `hand`.
In MoBL-ARMS the wrist rotation is split over two joints: coupler constraints drive
`wrist_hand_r3` (about half of the flexion angle) and `wrist_hand_r1` from flexion and deviation.

`build_model.py` then:

1. Sets the posture: arm at the side, elbow 90°, forearm pronated (palm down), deviation 0°. With
   the palm down, gravity pulls the hand into flexion.
2. Welds the 9 joints between the thorax and the wrist, using the transforms of the assembled
   posture, and checks that the hand does not move. OpenSim's `ModOpReplaceJointsWithWelds` lost
   this posture on MoBL-ARMS (the hand ended up hanging down), so it is not used.
3. Freezes FCU's moving path point (`FCU-P2`, which follows `pro_sup`) at its posture location.
   Without this OpenSim crashes once `pro_sup` is welded.
4. Holds deviation at 0° with fixed state bounds and a nearly free `brace_deviation` actuator.
   A constant coupler constraint pinned the wrong coordinate in OpenSim 4.6's assembler.
5. Keeps ECRL, ECRB, ECU, FCR, FCU and PL. The extrinsic finger muscles also cross the wrist, but
   they are assumed to be busy holding the cup; they can be added back in the config.
6. Replaces the muscles with DeGroote–Fregly muscles (rigid tendons) and adds one penalised reserve
   on wrist flexion.
7. Attaches the cup (0.3 kg, 8 cm distal and 4 cm palmar to the wrist).

Gravity torque at the wrist is computed from the potential energy with the constraints assembled,
so the coupled joint is included. It flexes the wrist over the whole range: 0.365 Nm at the start
(+30°) and 0.540 Nm at the target (−15°). The cup adds about 0.23 Nm to the hand's 0.29 Nm at 0°.

## Optimal control problem

The wrist moves from +30° (dropped) to −15° (extended) in 1.0 s with zero velocity at both ends,
and holds for the last 30 % of the time. The objective is muscle effort (sum of squared
excitations, reserve weighted ×1000) plus a soft tracking term on a minimum-jerk move followed by
a hold. Without the tracking term the effort optimum only reaches the target at t = 1 s and never
holds; the muscle coordination is still predicted by the solver. Moco CasADi solver,
Hermite–Simpson, tolerance 1e-3, 30 mesh intervals refined to 60.

## Baseline results (MoBL-ARMS)

| | |
|---|---|
| Coarse solve (30 intervals) | converged, 224 iterations, 18 min |
| Refined solve (60 intervals) | converged, 233 iterations, 28 min |
| Final wrist angle | −15.00° |
| Largest drift during the hold | 0.11° |
| Gravity torque, start / target | 0.365 / 0.540 Nm |
| Reserve torque, peak / RMS | 1.3e-4 / 4.0e-5 Nm (0.02 % of peak gravity torque) |
| Hold activation ECRB / ECRL / ECU | 0.106 / 0.089 / 0.034 |
| FCR, FCU, PL | at the 0.01 minimum |
| Brace torque on deviation, peak | 0.49 Nm |

ECRB and ECRL carry most of the load. The brace mainly absorbs their radial-deviation pull, which
ECU would otherwise have to balance.

## K1 on MoBL-ARMS (weakness sweep)

The maximum isometric force of ECRL, ECRB and ECU was scaled together and the baseline task was
solved again at each level. A level fails if the solver does not converge, the reserve exceeds 10 %
of the peak gravity torque, or the wrist drifts more than 2° from the target during the hold.

To keep the sweep practical, every level was solved on the coarse mesh only (30 intervals, about
8–17 minutes each), warm-started from the saved solution at the nearest strength level, with at most
600 iterations. Eight grid levels ran as two parallel chains, followed by three bisection steps.
Command: `sweep_weakness.py --coarse-only --warm-start --max-iter 600`.

| Extensor strength | Solver | Peak extensor activation | Reserve / gravity | Hold drift | Task |
|---|---|---|---|---|---|
| 100 % | converged | 0.12 | 0.01 % | 0.14° | passes |
| 50 % | converged | 0.27 | 0.05 % | 0.23° | passes |
| 30 % | converged | 0.47 | 0.13 % | 0.28° | passes |
| 20 % | converged | 0.72 | 0.28 % | 0.38° | passes |
| 15 % | converged | 0.97 | 0.50 % | 0.49° | passes |
| 12 % | converged | 1.00 | 2.3 % | 0.70° | passes |
| 11.75 % | converged | 1.00 | 2.8 % | 1.04° | passes |
| 11.5 % | converged | 1.00 | 3.7 % | 2.10° | fails (drift) |
| 11 % | converged | 1.00 | 6.1 % | 5.17° | fails (drift) |
| 10 % | iteration limit | 1.00 | 19 % | 7.8° | fails |
| 8 % | Error_In_Step_Computation | 1.00 | 53 % | 14.8° | fails |

**K1: the task fails between 11.5 % and 11.75 % of unimpaired extensor strength** (about 11.6 %,
coarse mesh). The planar model gave 10.62–10.75 %, so the two models agree to about one percentage
point.

From about 15 % strength down, the extensors are fully activated. Close to the threshold the wrist
does not collapse at once: the muscles still produce most of the torque, the reserve stays below
10 %, and the hand sags slowly during the hold. Hold drift is therefore the criterion that decides K1,
and the reserve criterion only takes over below about 10 %.

Convergence checks:

- 11.75 % was solved twice from different starting points (the 11.5 % and the 12 % solutions) and
  reached the same optimum both times (objective 2.6997), so the pass is reproducible.
- Restarting a near-threshold level from its own converged solution does not work: 11.75 % then hit
  the iteration limit, and 12 % converged to a much worse local optimum (objective 116.9 instead of
  2.49). In these solutions the extensor activations sit on their upper bound, and the interior-point
  solver moves away from it first. Starting from a neighbouring level avoids this.
- Refining the near-threshold levels to 60 intervals failed (11.5 %: Error_In_Step_Computation;
  12 %: no convergence from the poor coarse start). K1 is therefore a coarse-mesh result. A robust
  statement is that 12 % passes and 11 % clearly fails.

Files: `baseline_k1_sweep.csv`, `baseline_k1_summary.json`, `baseline_k1_sweep.png`, solutions in
`baseline_k1_solutions/`.

## K2 and K3 on MoBL-ARMS (spring vs. motor)

`assist_study.py`, coarse mesh (30 intervals), 600-iteration cap, every solve warm-started from the
20 % K1 solution. Two ideal devices act on wrist flexion: a motor (a coordinate actuator whose
optimal force is the torque limit; its control is weighted in the effort goal like one muscle
excitation) and a linear torsional spring with its rest angle at −60°, so it always pulls toward
extension. At each strength level the smallest motor limit (bracket 0–1 Nm, 6 bisection steps) and
the smallest stiffness (bracket 0–2 Nm/rad, 7 steps) that pass the K1 rules were found.

| Extensor strength | Motor limit | Spring stiffness | Spring peak torque | Spring / motor |
|---|---|---|---|---|
| 8 % | 0.28 Nm (0.25 fails) | 0.33 Nm/rad (0.31 fails) | 0.52 Nm | 1.85× |
| 5 % | 0.48 Nm (0.47 fails) | 0.75 Nm/rad (0.73 fails) | 1.18 Nm | 2.44× |

- **K2: a spring is enough at both levels**, but it needs 1.85–2.44× the motor's peak torque. A
  spring at a fixed rest angle gives its largest torque at the start of the lift (wrist flexed, +30°),
  where gravity is smallest, so it has to be oversized to cover the hold at −15°.
- At the minimum motor limit the motor runs at its limit, and the extensors are saturated (8 %) or
  nearly so (5 %); the passing level is decided by hold drift again.
- **K3:** the 0.75 Nm/rad spring (the 5 % requirement) cuts muscle effort by 96 % at 30 % strength
  and 65 % at full strength. At full strength the spring pulls harder than gravity at the start of the
  lift, so the flexors brake it (FCR peak excitation 0.20); the extensors stay near 0.01.
  Unassisted efforts are taken from the K1 sweep (same mesh and settings).

Solver notes: at 8 % the motor run at 0.5 Nm first hit the 600-iteration limit (otherwise passing:
reserve 0.7 %, drift 0.4°). The bisection then searched above 0.5 Nm; it was restarted between 0 and
0.5 Nm from the converged 0.5625 Nm solution, and 0.5 Nm then passed. The spring at 0.3125 Nm/rad
(8 %) ended with Restoration_Failed (drift 2.03°) and counts as a fail. All other solves converged.
The unassisted solve at 5 % was not run; 8 % already fails without help.

Compared with the planar model (8 %: 0.27 Nm motor, 0.28 Nm/rad spring; 5 %: 0.56 Nm, 0.69 Nm/rad),
the motor limits agree within 0.08 Nm and the spring stiffnesses within 0.06 Nm/rad. K3 differs more
(planar: 82 % at full strength, 86 % at 30 %).

Files: `baseline_assist_runs.csv`, `baseline_assist_summary.json`, `baseline_assist.png`, solutions
in `baseline_assist_solutions/`.

## Planar model check

The planar model has a fixed pronated forearm, a hand on one pin joint, one lumped extensor (782 N,
11.8 mm moment arm) and one lumped flexor (888 N, 18.5 mm). Forces and moment arms come from the
MyoSuite MyoHand model (derived from MoBL-ARMS); hand mass and centre of mass come from Winter
(2009); fibre and tendon lengths are assumed. On the same task it gives a gravity torque of
0.359 / 0.497 Nm, a hold error of 0.057°, reserve 0.02 % and extensor activation 0.084, close to
MoBL-ARMS.

## Early K1–K3 results (planar model)

- K1 (`sweep_weakness.py`): the extensor maximum force was scaled from 100 % down to 4 %. A level
  counts as failed if the solver fails, the reserve exceeds 10 % of the gravity torque, or the hold
  drifts more than 2°. The task fails below 10.62–10.75 % of unimpaired strength.
- K2 (`assist_study.py`): at 8 % strength an ideal motor needs 0.27 Nm, or a spring of 0.28 Nm/rad
  (rest angle −60°, peak 0.44 Nm). At 5 % strength: 0.56 Nm, or 0.69 Nm/rad (peak 1.08 Nm). A spring
  is enough in both cases but needs 1.6–1.9× the motor's peak torque.
- K3: the 0.69 Nm/rad spring cuts muscle effort by 82 % at full strength and 86 % at 30 % strength.

The unassisted solves at 4 % and 5 % strength hit the iteration limit; both levels fail on every
criterion anyway. The motor effort weight (1.0) and the spring rest angle are modelling choices.

## Route B: environment check (P2)

`myoHandObjHoldFixed-v0` was picked from the 226 registered MyoSuite environments. 200 random steps
run without errors (observation 91, action 39). The wrist joints `flexion`, `deviation`, `pro_sup`
and the muscles ECRL, ECRB, ECU, FCR, FCU, PL are available by name (`myosuite_smoke.md`).

## Cup-mass sensitivity (planar model, December 2026)

K1 and K2 were repeated on the planar model with a 0.45 kg and a 0.6 kg cup, and the 0.3 kg case
was re-run with the same settings (refined mesh, cold starts, 2000-iteration cap). Doubling the
cup moves the K1 threshold from 10.66-10.69 % to 13.08-13.13 % of unimpaired extensor strength;
at 8 % strength the motor limit rises from 0.266 Nm to 0.50 Nm, and a spring is still enough but
needs a higher peak torque than the motor in every case. Three solves hit the iteration limit, all
at levels that fail the task anyway. Full table: `planar_cup_mass.md`.

## Route B (P4, December 2026)

### Set-up

- Model: MyoSuite MyoHand in MuJoCo (`route_b_rl/wrist_motor_env.py`). The MyoSuite task comes
  palm up, where gravity extends the wrist; the forearm is turned palm down so that gravity drops
  the hand into flexion, as in Route A. Only wrist flexion moves; the six Route A wrist muscles are
  kept, with the extensors at 8 % strength; a 0.3 kg cup is fixed to the hand (8 cm distal, 4 cm
  palmar); an ideal wrist motor is limited to 1.5 Nm. Gravity torque at the wrist with the 0.3 kg
  cup: 0.250 Nm at +30 degrees, 0.387 Nm at -15 degrees (MoBL-ARMS: 0.365 / 0.540 Nm; the MyoSuite
  hand is lighter, 0.44 kg against 0.58 kg).
- Task: as in Route A, +30 degrees to -15 degrees in 0.7 s, then hold until 1.0 s; control every
  0.01 s. Hold error = largest deviation from the target during the hold (t >= 0.7 s). A trial
  passes with a hold error of at most 2 degrees, the K1 limit, which is also the K4 rule; 5 degrees
  (the rule first proposed in the methodology deck) is also reported.
- Controllers: fixed plan (motor torque from inverse dynamics of the nominal 0.3 kg case, replayed
  by time without feedback); PD feedback (Kp 20 Nm/rad, Kd 0.1 Nm s/rad) with gravity feedforward
  for the nominal cup; PPO motor only (the policy sets the motor torque, muscles at excitation
  0.01); PPO muscles + motor (the policy also sets the six muscle excitations and tracks the
  MoBL-ARMS Moco wrist motion, with a Moco-style effort penalty).
- Training: PPO (Stable-Baselines3 2.9.2, network 2 x 64), 3 seeds per mode, 2 M steps each,
  1288-1325 s (about 22 min) per run on the laptop. Every motor-only seed passed the 2 degree rule
  in all training evaluations from 100 000 steps on, the muscles + motor seeds from 200 000 to
  250 000 steps on (`route_b/training/`).
- Evaluation: 20 trials per controller and condition, same trial seeds for every controller.
  Conditions: cup 0.30 kg (training case), 0.45, 0.60, 0.90, 1.20 kg; a downward push of 4, 8, 12
  or 16 N on the 0.3 kg cup for 0.1 s starting between 0.75 and 0.85 s.

### Robustness (hold error in degrees, mean of 20 trials; PPO: mean of 3 seeds)

| Controller | 0.3 kg cup | 0.45 kg | 0.6 kg | 4 N push |
|---|---|---|---|---|
| Fixed plan, no feedback | pass (0.53) | fail (18.66) | fail (31.84) | fail (7.04) |
| PD + gravity feedforward | pass (0.04) | pass (0.39) | pass (0.77) | pass (1.23) |
| PPO motor only | pass (0.32) | pass (0.68) | pass (1.41) | pass (1.67) |
| PPO muscles + motor | pass (0.26) | pass (0.85) | pass (1.54) | pass (1.05) |

Every PPO seed passes every trial in these four conditions. With the motor switched off the wrist
drops (hold error about 60 degrees in every condition).

Where the controllers break (2 degree rule, 5 degree rule in brackets):

| Controller | 0.9 kg cup | 1.2 kg cup | 8 N push | 12 and 16 N push |
|---|---|---|---|---|
| Fixed plan | fail (fail) | fail (fail) | fail (fail) | fail (fail) |
| PD | pass (pass), 1.52 | fail (fail), 6.29 | fail (pass), 2.46 | fail (fail) |
| PPO motor only | fail (pass), 3.07 | fail (fail), 6.85 | fail (pass), 3.91 | fail (fail) |
| PPO muscles + motor | fail (pass), 3.10 | fail (seeds 0/20, 20/20, 20/20 pass), 4.93 | seeds 0/20, 0/20, 18/20 pass (pass), 2.73 | fail (fail) |

Numbers after the verdicts are mean hold errors in degrees. From 1.2 kg and 12 N on, every
controller fails the 2 degree rule and the motor runs at or close to its 1.5 Nm limit (peak
1.37-1.50 Nm). The muscles + motor policy is the only one that still passes the 5 degree rule at
1.2 kg, with the two seeds whose motor peak stays below the limit (1.40 and 1.42 Nm).

Muscles + motor against motor only (0.3 kg cup, mean of 3 seeds): motor peak torque 0.865 Nm
against 1.075 Nm (-20 %), RMS motor torque 0.557 Nm against 0.752 Nm (-26 %). The muscles take
over only a small part of the load: in `route_b/muscles_motor.png` (seed 1) the extensor
activations stay below about 0.15.

### Hypothesis H3

H3 (methodology deck): with a heavier cup, pushes or fatigue, the replayed Moco plan fails more
often than the RL policy, while the RL policy uses more effort in normal conditions.

| Claim | Result | Verdict |
|---|---|---|
| The replayed plan fails more often than RL under disturbances | the plan fails with +50 % and +100 % cup mass and a 4 N push (7-32 degrees); RL passes, 3 of 3 seeds | supported |
| RL uses more effort in normal conditions | motor-only RL and the plan both have an RMS motor torque of 0.75 Nm at 0.3 kg | not supported |
| (not claimed) RL beats classical feedback | PD passes the 2 degree rule up to 0.9 kg, RL only up to 0.6 kg | no, PD is better here |
| (not claimed) muscles + motor helps at the limits | the only controller with passes at 1.2 kg (5 degree rule, 2 of 3 seeds) and at 8 N (2 degree rule, one seed, 18 of 20 trials) | weak first evidence |

Fatigue and a Moco plan re-solved for the disturbance have not been tested yet, so this is a
preview of K4, not the full K4.

### Caveats

- The trials differ only in the start angle (within +/-2 degrees) and the push start time, and the
  controllers are deterministic, so the 20 trials of one case are nearly identical. Pass rates are
  therefore close to 0 or 1.
- The "plan" here is an inverse-dynamics plan on the MyoSuite model, not a Moco solution replayed
  on it; the MoBL-ARMS Moco motion is only used as the reference of the muscles + motor policy.
- The cup is fixed to the hand, so it cannot be dropped; success is judged by the wrist angle.

### Why Route B torques are not a K2 result

The Route B motor torques (peak 1.07 Nm motor only, 0.86 Nm muscles + motor, 0.3 kg cup) are much
larger than the MoBL-ARMS K2 motor limit at 8 % strength (0.28 Nm, coarse mesh), but they are not
comparable: the MyoSuite hand is lighter (0.44 against 0.58 kg), the MyoSuite wrist joint has
damping (0.25 Nm s/rad) that MoBL-ARMS does not have, and in the Moco solutions the weak extensors
work at full activation together with the motor, while in the motor-only policy they are held at
0.01 and in the muscles + motor policy they are only lightly used. K4 compares controllers inside
one model, where these differences affect every controller equally.

Files: `route_b/` (summaries, figures, training curves, the six trained policies and a README),
videos in `videos/`.

## Figures

- `baseline_wrist_angle.png`, `baseline_activations.png`, `baseline_reserve_torque.png`,
  `baseline_mean_activation.png`: MoBL-ARMS baseline.
- `planar_*.png`: the same plots for the planar model, plus `planar_model_schematic.png`.
- `baseline_k1_sweep.png`: K1 on MoBL-ARMS (activation, reserve and hold drift against strength).
- `baseline_assist.png`: K2/K3 on MoBL-ARMS (assist needed, effort saved).
- `planar_k1_sweep.png`, `planar_assist.png`: K1–K3 on the planar model.
- `pipeline_diagram.png`: method overview.
- `route_b/learning_curves.png`, `route_b/angle_06kg.png`, `route_b/muscles_motor.png`: Route B.
- `videos/`: MoBL-ARMS and MyoSuite videos (see `README.md` in this folder).

## Limitations

- K1 on MoBL-ARMS is a coarse-mesh result; refinement near the threshold did not converge.
- K2 and K3 on MoBL-ARMS are coarse-mesh results with one spring rest angle (−60°) and one motor
  effort weight; the hold-drift rule depends on the weight of the tracking term.
- Deviation is braced at 0° in the baseline.
- Finger muscles are left out.
- The hold is shaped by a tracking term, so the kinematics are partly prescribed.
- MoBL-ARMS solves take 8–17 minutes on the coarse mesh and about 45 minutes with refinement, which
  limits how many sweep points are practical.
- One generic adult and one 1 s task: the results are relative, not clinical predictions.

## Next steps (towards P5, 13 January 2027)

- Full K4: fatigue as a disturbance, randomised disturbance sizes and timing, and a Moco plan
  re-solved knowing the disturbance, next to the replayed plan, PD and the RL policies.
- Sensitivity to movement time and a free wrist deviation (cup mass is done on the planar model).
- Spring stiffness and rest angle as Moco parameters, and a finer-mesh check of K2.
