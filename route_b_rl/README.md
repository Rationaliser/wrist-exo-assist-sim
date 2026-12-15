# route_b_rl: reinforcement learning in MyoSuite (Route B)

Route B learns a feedback controller for the same wrist task with PPO (Proximal Policy
Optimization, Stable-Baselines3) in MyoSuite, a MuJoCo musculoskeletal model. Run every script
with the `wrist-myosuite` environment from the repository root; set `MUJOCO_GL=egl` for
off-screen rendering. Results are in `results/route_b/` and `results/SUMMARY.md`.

| Script | What it does | Writes |
|---|---|---|
| `smoke_test.py` | Lists the registered MyoSuite environments, runs 200 random steps in `myoHandObjHoldFixed-v0` and reports the wrist joints and muscles by name. | `results/myosuite_smoke.md`, `results/myosuite_frames/` |
| `check_gravity.py` | Gravity torque on the MyoSuite wrist flexion joint for different forearm rotations; shows that the shipped task is palm up (gravity extends the wrist) and palm down is needed. | prints only |
| `wrist_motor_env.py` | The task environment (Gymnasium): MyoHand palm down, only wrist flexion free, the six Route A wrist muscles with the extensors scaled (default 8 %), a cup fixed to the hand, an ideal wrist motor. Modes `motor` (policy sets the motor torque) and `muscles+motor` (also the six muscle excitations); the reference can be minimum-jerk or the MoBL-ARMS Moco motion. | - |
| `wrist_eval.py` | Runs one episode and applies the pass rules: hold error (largest deviation from the target for t >= 0.7 s) at most 2 degrees (the K1 limit, also used for K4) or 5 degrees (the looser rule first proposed in the methodology deck; called `K4_LIMIT_DEG` in the code). | - |
| `baselines_motor.py` | Controllers without learning: the fixed plan (inverse-dynamics torque of the nominal case, replayed by time) and PD feedback with gravity feedforward (Kp 20 Nm/rad, Kd 0.1 Nm s/rad). | - |
| `train_ppo_motor.py` | Trains one PPO policy (one seed). Resumes from the latest checkpoint if interrupted and stops cleanly when free memory runs low. | `<out>/seed<k>/final_model.zip`, `best_model.zip`, `checkpoints/`, `eval.csv`, `config.json`, `timing.csv` |
| `evaluate_motor.py` | Evaluates the motor-only PPO seeds, the fixed plan, PD and motor off under heavier cups and pushes. | `summary.csv`, `summary.json`, `episodes.csv`, `traces.npz`, figures, optional video |
| `evaluate_muscles.py` | Evaluates the muscles + motor policies against the best motor-only seed, PD and the fixed plan, including muscle effort. | `muscles_summary.csv`, `muscles_summary.json`, `muscles_episodes.csv`, `muscles_motor.png` |
| `demo_route_b.py` | Live-demo steps 8 to 10: motor off (`drop`), trained policy with the 0.3 kg cup (`policy`), 0.6 kg cup and a 4 N push (`robust`). Reads the motor-only policy from `results/tmp/p4/ppo/seed<k>/final_model.zip`. | videos and a figure in `--out` |

Training outputs go to `results/tmp/` (not in git). The six trained policies used for the results
are kept in `results/route_b/policies/`; `results/route_b/README.md` explains how to put them
where `demo_route_b.py` expects them. The commands that produced the results are in the main
`README.md`.
