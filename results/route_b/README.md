# Route B results (MyoSuite, December 2026)

All files in this folder come from one model: the MyoSuite MyoHand in MuJoCo
(`route_b_rl/wrist_motor_env.py`), changed to match the Route A task. The forearm is held palm
down, only wrist flexion moves, the six wrist muscles of Route A are kept with the extensors (ECRL,
ECRB, ECU) at 8 % of their maximum force, a 0.3 kg cup is fixed to the hand (8 cm distal, 4 cm
palmar of the wrist), and an ideal motor on wrist flexion is limited to 1.5 Nm. The task is the
Route A task: from +30 degrees (dropped) to -15 degrees (extended) in 0.7 s, then hold until 1.0 s.

Terms used below:

- **Hold error**: the largest distance (degrees) between the wrist angle and the target during the
  hold (t >= 0.7 s) of one trial. A trial passes with a hold error of at most 2 degrees (the K1
  limit, also used for K4); the looser 5 degree rule first proposed in the methodology deck is
  reported as well.
- **Controllers**: the fixed plan (the motor torque that makes the nominal 0.3 kg case follow the
  reference exactly, replayed by time without looking at the wrist angle), PD (proportional-
  derivative feedback on the angle error, Kp 20 Nm/rad, Kd 0.1 Nm s/rad, plus a feedforward torque
  that holds the nominal hand and cup), and PPO policies (neural networks trained by reinforcement
  learning with Proximal Policy Optimization). "Motor only": the policy sets the motor torque and the
  muscles stay at excitation 0.01. "Muscles + motor": the policy also sets the six muscle
  excitations and tracks the MoBL-ARMS Moco wrist motion.
- **Conditions**: cup 0.30 kg (training case), 0.45, 0.60, 0.90 and 1.20 kg, and a downward push of
  4, 8, 12 or 16 N on the 0.3 kg cup for 0.1 s, starting at a random time between 0.75 and 0.85 s.
  20 trials per controller and condition, with the same trial seeds for every controller.

Caveat: the trials only differ in the start angle (random within +/-2 degrees) and the push start
time, and the controllers are deterministic, so the 20 trials of one case are nearly identical.
Pass rates are therefore close to 0 or 1 and describe one situation, not a spread of situations.

## Files

| File | Content |
|---|---|
| `summary.csv`, `summary.json` | Motor-only evaluation (`route_b_rl/evaluate_motor.py`): PPO seeds 0-2, fixed plan, PD and motor off; pass rates (2 and 5 degree rules), hold error (mean and max), peak and RMS motor torque per controller and condition. The JSON also holds the settings, PD gains, push settings and the gravity torque at the wrist for each cup mass. |
| `muscles_summary.csv`, `muscles_summary.json` | Muscles + motor evaluation (`route_b_rl/evaluate_muscles.py`): PPO muscles + motor seeds 0-2 against the best motor-only seed, PD and the fixed plan, with muscle effort (integral of the summed squared excitations of the six wrist muscles). The reference path in the JSON was made relative to the repository. |
| `learning_curves.png` | Training of the motor-only PPO policies (3 seeds): hold error (log scale) and share of evaluation episodes passing the 2 degree rule against training steps (10 episodes every 50 000 steps, 0.3 kg cup). |
| `angle_06kg.png` | Wrist angle against time with a 0.6 kg cup (first test trial): fixed plan, PD and motor-only PPO seed 0, with the reference, the hold and the 2 degree band. |
| `muscles_motor.png` | Muscles + motor policy (seed 1, the best seed of that mode), 0.3 kg cup, first test trial: wrist angle with the MoBL-ARMS reference, motor torque and the six muscle activations. |
| `training/<mode>_seed<k>_eval.csv` | The training-time evaluation of each run (10 episodes every 50 000 steps): pass rates, mean hold error, peak and RMS motor torque, available memory. |
| `policies/` | The six trained policies (final models after 2 M steps, Stable-Baselines3 2.9.2) and `training_runs.json` (settings, reward, steps, wall time and training evaluation of each run). |

## Reusing the trained policies

`demo/live_myosuite.py` and `analysis/render_myosuite_grid.py` load the policies from `policies/`
directly. The live demo (`demo/live_demo.sh`, steps 9 and 10, through
`route_b_rl/demo_route_b.py`) reads the motor-only policy from the training folder
`results/tmp/p4/ppo/seed<k>/final_model.zip` instead. On a machine without that folder, copy the
policies there first (from the repository root):

```bash
for s in 0 1 2; do
  mkdir -p results/tmp/p4/ppo/seed$s
  cp results/route_b/policies/motor_only_seed$s.zip results/tmp/p4/ppo/seed$s/final_model.zip
done
```

Without `results/tmp/p4/eval/summary.json` the demo uses seed 0, which is also the best motor-only
seed in `summary.json`.

## Not comparable with Route A K2

The motor torques here are not a K2 result. The MyoSuite hand is lighter than MoBL-ARMS (0.44 kg
against 0.58 kg), the MyoSuite wrist joint has damping (0.25 Nm s/rad) that MoBL-ARMS does not
have, and in the motor-only mode the weak extensors are held at excitation 0.01 instead of helping
as they do in the Moco solutions, so the motor carries almost all of the load. K4 compares
controllers inside one model, where these differences affect every controller in the same way.
