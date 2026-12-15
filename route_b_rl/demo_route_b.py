"""Route B live-demo steps (MyoSuite MyoHand in MuJoCo, palm down, extensors at 8 %).

    python route_b_rl/demo_route_b.py drop   --out DIR   # motor off: the wrist drops
    python route_b_rl/demo_route_b.py policy --out DIR   # trained motor-only PPO, 0.3 kg cup
    python route_b_rl/demo_route_b.py robust --out DIR   # 0.6 kg cup and a 4 N push:
                                                         # fixed plan vs PPO vs PD

Prints plain pass/fail lines (hold error <= 2 deg; the 5 deg rule of K4 is noted) and writes videos and a figure to DIR.
The trained policy is read from results/tmp/p4/ppo (best seed in eval/summary.json, else seed 0);
--model overrides it.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wrist_eval import K1_LIMIT_DEG, K4_LIMIT_DEG, run_episode  # noqa: E402
from wrist_motor_env import WristMotorEnv  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
PPO_DIR = REPO / "results" / "tmp" / "p4" / "ppo"
LIMIT = 1.5


def camera(env):
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = env.info["wrist_axis_world"] + 0.06 * env.info["distal"] + np.array([0, 0, -0.03])
    cam.distance, cam.azimuth, cam.elevation = 0.55, 180.0, -5.0
    return cam


def frames_of(env, ctrl, seed, size=(480, 640)):
    r = mujoco.Renderer(env.model, *size)
    cam = camera(env)
    imgs = []
    obs, _ = env.reset(seed=seed)
    r.update_scene(env.data, camera=cam)
    imgs.append(r.render())
    done = False
    while not done:
        a = ctrl(obs)
        obs, _, te, tr, _ = env.step(a)
        done = te or tr
        r.update_scene(env.data, camera=cam)
        imgs.append(r.render())
    r.close()
    return imgs


def write_video(path, frames):
    import imageio
    imageio.mimsave(path, frames, fps=20, macro_block_size=8)   # 5x slow motion
    print(f"    video: {path}")


def load_policy(model_path):
    from stable_baselines3 import PPO
    if model_path is None:
        seed = 0
        summ = REPO / "results" / "tmp" / "p4" / "eval" / "summary.json"
        if summ.exists():
            seed = json.loads(summ.read_text()).get("best_seed", 0)
        model_path = PPO_DIR / f"seed{seed}" / "final_model.zip"
    m = PPO.load(model_path, device="cpu")
    print(f"    policy: {Path(model_path).relative_to(REPO) if str(model_path).startswith(str(REPO)) else model_path}")
    return lambda obs: m.predict(obs, deterministic=True)[0]


def line(name, m):
    e = m["hold_max_error_deg"]
    verdict = "PASS" if e <= K1_LIMIT_DEG else ("PASS (5 deg rule only)" if e <= K4_LIMIT_DEG else "FAIL")
    print(f"    {name:<28} {verdict:<22} hold error {m['hold_max_error_deg']:5.1f} deg, "
          f"final angle {m['final_deg']:+6.1f} deg (target -15), peak motor {m['tau_peak_Nm']:.2f} Nm")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=["drop", "policy", "robust"])
    ap.add_argument("--out", default="/tmp/wrist_demo")
    ap.add_argument("--model", default=None)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    seed = 50_000

    if args.what == "drop":
        env = WristMotorEnv(motor_limit=LIMIT, cup_mass=0.30)
        print(f"    gravity torque on the wrist with the 0.3 kg cup: {env.gravity_torque(30):.2f} Nm at +30 deg, "
              f"{env.gravity_torque(-15):.2f} Nm at -15 deg")
        off = lambda obs: np.zeros(1)  # noqa: E731
        line("motor off", run_episode(env, off, seed=seed))
        write_video(out / "routeB_motor_off.mp4", frames_of(env, off, seed))

    elif args.what == "policy":
        env = WristMotorEnv(motor_limit=LIMIT, cup_mass=0.30)
        pol = load_policy(args.model)
        line("PPO, 0.3 kg cup", run_episode(env, pol, seed=seed))
        write_video(out / "routeB_ppo_cup030.mp4", frames_of(env, pol, seed))

    else:
        from baselines_motor import OpenLoopPlan, PDController
        from evaluate_motor import RandomPushEnv
        nominal = WristMotorEnv(motor_limit=LIMIT, cup_mass=0.30)
        plan, pdc = OpenLoopPlan(nominal), PDController(nominal)
        pol = load_policy(args.model)
        heavy = WristMotorEnv(motor_limit=LIMIT, cup_mass=0.60)
        push = RandomPushEnv(4.0, 0.1, (0.75, 0.85), motor_limit=LIMIT, cup_mass=0.30)
        for cname, env in (("0.6 kg cup", heavy), ("0.3 kg cup + 4 N push", push)):
            print(f"  {cname}:")
            for name, c in (("fixed plan (no feedback)", plan), ("PPO", pol), ("PD", pdc)):
                line(name, run_episode(env, c, seed=seed))
        small = (240, 320)
        a = frames_of(heavy, plan, seed, small)
        b = frames_of(heavy, pol, seed, small)
        write_video(out / "routeB_cup060_plan_vs_ppo.mp4",
                    [np.concatenate([x, y], axis=1) for x, y in zip(a, b)])
        print("    (left: fixed plan, right: PPO)")
    print(f"    ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
