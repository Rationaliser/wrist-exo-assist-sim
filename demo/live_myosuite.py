"""Live MuJoCo window for Route B: four wrist controllers, one after another, at 1/5 speed.

    python demo/live_myosuite.py --cup 0.6            # 0.6 kg cup (twice the training cup)
    python demo/live_myosuite.py --cup 0.3 --push 4   # 0.3 kg cup and a 4 N push during the hold

Model: MyoSuite MyoHand in MuJoCo, forearm palm down, wrist extensors at 8 % strength, ideal wrist
motor limited to 1.5 Nm (route_b_rl/wrist_motor_env.py). Order of the controllers:
fixed plan (no feedback), PD + gravity feedforward, PPO motor only (seed 0), PPO muscles + motor
(seed 0). Each run uses the same settings as route_b_rl/evaluate_muscles.py (episode seed 50000,
deterministic policies), so the printed hold errors are those of one evaluation episode.
Pass rule: hold error <= 2 deg (as K1); the K4 rule of 5 deg is also named.

Trained policies are read from results/tmp/p4/ppo and results/tmp/p4/ppo_muscles (the training
output folders) when they exist, otherwise from results/route_b/policies/ (the copies in git).

Muscle colours follow activation (extensors blue, flexors orange, grey when idle). Mouse: left drag
rotates, right drag pans, the wheel zooms. Closing the window stops the script.
Run with the wrist-myosuite environment, from any folder.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "route_b_rl"))
import mujoco  # noqa: E402
import mujoco.viewer  # noqa: E402
import numpy as np  # noqa: E402
from stable_baselines3 import PPO  # noqa: E402

from baselines_motor import OpenLoopPlan, PDController  # noqa: E402
from demo_route_b import camera  # noqa: E402
from evaluate_motor import RandomPushEnv  # noqa: E402
from wrist_eval import K1_LIMIT_DEG, K4_LIMIT_DEG, run_episode  # noqa: E402
from wrist_motor_env import WRIST_MUSCLES, WristMotorEnv  # noqa: E402

TRAINED = {"motor_only": REPO / "results" / "tmp" / "p4" / "ppo",
           "muscles_motor": REPO / "results" / "tmp" / "p4" / "ppo_muscles"}
SHIPPED = REPO / "results" / "route_b" / "policies"
SEED = 50_000
EXT, FLX, PALE = np.array([0.16, 0.47, 0.84]), np.array([0.92, 0.41, 0.20]), np.array([0.45, 0.45, 0.45])


def find_policy(mode, seed=0):
    """(model file, environment settings) for one trained policy."""
    run = TRAINED[mode] / f"seed{seed}"
    if (run / "final_model.zip").exists() and (run / "config.json").exists():
        kw = json.loads((run / "config.json").read_text())["env_kwargs"]
        path = run / "final_model.zip"
    elif (SHIPPED / f"{mode}_seed{seed}.zip").exists():
        runs = json.loads((SHIPPED / "training_runs.json").read_text())["runs"]
        kw = next(r for r in runs if r["mode"] == mode and r["seed"] == seed)["env_kwargs"]
        path = SHIPPED / f"{mode}_seed{seed}.zip"
    else:
        sys.exit(f"No trained {mode} policy for seed {seed}: expected {run / 'final_model.zip'} "
                 f"or {SHIPPED / f'{mode}_seed{seed}.zip'}.")
    kw = dict(kw)
    kw.pop("cup_mass", None)
    ref = kw.get("reference", "min-jerk")
    if ref != "min-jerk":
        p = Path(ref)
        kw["reference"] = str(p if p.is_absolute() and p.exists() else REPO / "results" / p.name)
    return path, kw


def policy(path):
    m = PPO.load(path, device="cpu")
    return lambda obs: m.predict(obs, deterministic=True)[0]


def tint(model, act, env):
    for name, aid in zip(WRIST_MUSCLES, env.muscles):
        if model.actuator_trntype[aid] == mujoco.mjtTrn.mjTRN_TENDON:
            w = min(float(np.clip(act[model.actuator_actadr[aid]], 0, 1)) / 0.15, 1.0)
            base = EXT if name in ("ECRL", "ECRB", "ECU") else FLX
            model.tendon_rgba[model.actuator_trnid[aid, 0]] = [*((1 - w) * PALE + w * base), 1.0]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cup", type=float, default=0.6, help="cup mass in kg (training used 0.3)")
    ap.add_argument("--push", type=float, default=0.0, help="downward push on the cup in N (0 = none)")
    ap.add_argument("--slow", type=float, default=5.0, help="slow-motion factor")
    ap.add_argument("--pause", type=float, default=2.0, help="pause between controllers in s")
    args = ap.parse_args()

    mot_path, mot_kw = find_policy("motor_only")
    mus_path, mus_kw = find_policy("muscles_motor")

    def make(kw):
        if args.push > 0:
            return RandomPushEnv(args.push, 0.1, (0.75, 0.85), cup_mass=args.cup, **kw)
        return WristMotorEnv(cup_mass=args.cup, **kw)

    nominal = WristMotorEnv(cup_mass=0.30, **mot_kw)
    ctrls = [("Fixed plan (no feedback)", OpenLoopPlan(nominal), mot_kw),
             ("PD + gravity feedforward", PDController(nominal), mot_kw),
             ("RL motor only (PPO, seed 0)", policy(mot_path), mot_kw),
             ("RL muscles + motor (PPO, seed 0)", policy(mus_path), mus_kw)]
    cond = f"cup {args.cup:.2f} kg" + (f" + {args.push:g} N push" if args.push > 0 else "")
    print(f"MyoSuite hand, palm down, extensors 8 %, motor <= 1.5 Nm, {cond}; {args.slow:g}x slow motion",
          flush=True)
    print(f"policies: {mot_path.relative_to(REPO)}, {mus_path.relative_to(REPO)}", flush=True)

    shown = make(mot_kw)                           # the model the window draws; states are copied into it
    shown.reset(seed=SEED)
    with mujoco.viewer.launch_passive(shown.model, shown.data, show_left_ui=False, show_right_ui=False) as v:
        cam = camera(shown)
        v.cam.type, v.cam.lookat[:] = cam.type, cam.lookat
        v.cam.distance, v.cam.azimuth, v.cam.elevation = cam.distance, cam.azimuth, cam.elevation
        for name, ctrl, kw in ctrls:
            if not v.is_running():
                break
            m = run_episode(make(kw), ctrl, seed=SEED)
            e = m["hold_max_error_deg"]
            verdict = "PASS" if e <= K1_LIMIT_DEG else ("FAIL 2 deg, PASS 5 deg" if e <= K4_LIMIT_DEG else "FAIL")
            line = f"{name:<34} {verdict:<22} hold error {e:5.2f} deg, final {m['final_deg']:+6.1f} deg (target -15)"
            print(line, flush=True)
            try:
                v.set_texts((mujoco.mjtFontScale.mjFONTSCALE_150, mujoco.mjtGridPos.mjGRID_TOPLEFT,
                             f"{name}\n{cond}", f"\n{verdict}, hold error {e:.1f} deg"))
            except AttributeError:     # older MuJoCo viewers have no text overlay
                pass
            env = make(kw)
            obs, _ = env.reset(seed=SEED)
            done = False
            while not done and v.is_running():
                t0 = time.time()
                obs, _, te, tr, _ = env.step(ctrl(obs))
                done = te or tr
                with v.lock():
                    shown.data.qpos[:] = env.data.qpos
                    shown.data.qvel[:] = env.data.qvel
                    shown.data.act[:] = env.data.act
                    shown.data.xfrc_applied[:] = env.data.xfrc_applied
                    shown.data.time = env.data.time
                    mujoco.mj_forward(shown.model, shown.data)
                    tint(shown.model, shown.data.act, shown)
                v.sync()
                time.sleep(max(0.0, env.dt * args.slow - (time.time() - t0)))
            t_end = time.time()
            while v.is_running() and time.time() - t_end < args.pause:
                v.sync()
                time.sleep(0.05)
    print("done", flush=True)
    sys.stdout.flush()
    os._exit(0)          # skip the OpenGL teardown at interpreter exit (it dumped core in a test)


if __name__ == "__main__":
    main()
