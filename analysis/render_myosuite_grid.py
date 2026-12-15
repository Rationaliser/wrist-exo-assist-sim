"""2x2 MyoSuite video: fixed plan, PD, PPO motor only and PPO muscles + motor, with labels burned in.

Route B model: MyoSuite MyoHand in MuJoCo, palm down, extensors at 8 %, wrist motor <= 1.5 Nm.
Same set-up as route_b_rl/evaluate_muscles.py (same environment settings per controller, episode
seed 50000, deterministic policies) and the same camera as route_b_rl/demo_route_b.py, 5x slow
motion. Muscle (tendon) colours follow activation in every panel: extensors blue, flexors orange,
grey = low activation. Trained policies are read as in demo/live_myosuite.py (training folders in
results/tmp/p4 if present, otherwise results/route_b/policies/).

Usage (wrist-myosuite env), as used for the videos in results/videos/:
    MUJOCO_GL=egl python analysis/render_myosuite_grid.py --condition cup060 \
        --out results/videos/myosuite_cup060_grid.mp4
    MUJOCO_GL=egl python analysis/render_myosuite_grid.py --condition push4 \
        --out results/videos/myosuite_push4N_grid.mp4
"""
import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "route_b_rl"))
sys.path.insert(0, str(REPO / "demo"))
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from stable_baselines3 import PPO  # noqa: E402

from baselines_motor import OpenLoopPlan, PDController  # noqa: E402
from demo_route_b import camera  # noqa: E402
from evaluate_motor import RandomPushEnv  # noqa: E402
from wrist_eval import HOLD_START_S, K1_LIMIT_DEG, K4_LIMIT_DEG, run_episode  # noqa: E402
from wrist_motor_env import WRIST_MUSCLES, WristMotorEnv  # noqa: E402
from live_myosuite import find_policy  # noqa: E402

SEED = 50_000
PH, PW = 360, 480            # rendered panel size
HEAD, FOOT, BANNER = 34, 30, 48
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"        # Ubuntu default fonts
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
EXT_RGB, FLX_RGB, PALE = np.array([0.16, 0.47, 0.84]), np.array([0.92, 0.41, 0.20]), np.array([0.45, 0.45, 0.45])


def make_env(cond, kw):
    if cond == "cup060":
        return WristMotorEnv(cup_mass=0.60, **kw)
    return RandomPushEnv(4.0, 0.1, (0.75, 0.85), cup_mass=0.30, **kw)


def policy(path):
    m = PPO.load(path, device="cpu")
    return lambda obs: m.predict(obs, deterministic=True)[0]


def tint(env):
    """Colour each wrist muscle's tendon by its current activation."""
    m, d = env.model, env.data
    for name, aid in zip(WRIST_MUSCLES, env.muscles):
        if m.actuator_trntype[aid] != mujoco.mjtTrn.mjTRN_TENDON:
            continue
        a = float(np.clip(d.act[m.actuator_actadr[aid]], 0, 1))
        base = EXT_RGB if name in ("ECRL", "ECRB", "ECU") else FLX_RGB
        w = min(a / 0.15, 1.0)                    # full colour from activation 0.15 up
        m.tendon_rgba[m.actuator_trnid[aid, 0], :3] = (1 - w) * PALE + w * base
        m.tendon_rgba[m.actuator_trnid[aid, 0], 3] = 1.0


def rollout(env, ctrl):
    """One episode; returns frames and the hold error computed as in wrist_eval.run_episode."""
    for aid in env.muscles:
        if env.model.actuator_trntype[aid] == mujoco.mjtTrn.mjTRN_TENDON:
            env.model.tendon_width[env.model.actuator_trnid[aid, 0]] *= 1.8
    r = mujoco.Renderer(env.model, PH, PW)
    cam = camera(env)
    obs, _ = env.reset(seed=SEED)
    frames, t, q = [], [], []

    def grab():
        tint(env)
        r.update_scene(env.data, camera=cam)
        frames.append(r.render().copy())

    grab()
    done = False
    while not done:
        obs, _, te, tr, info = env.step(ctrl(obs))
        done = te or tr
        t.append(info["t"]); q.append(info["q_deg"])
        grab()
    r.close()
    t, q = np.asarray(t), np.asarray(q)
    hold = t >= HOLD_START_S - 1e-9
    err = float(np.max(np.abs(q[hold] - env.end_deg)))
    return frames, err, float(q[-1])


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:                      # other systems: Pillow's built-in font
        return ImageFont.load_default(size)


def verdict(e):
    if e <= K1_LIMIT_DEG:
        return "PASS (2° rule)", (27, 140, 90)
    if e <= K4_LIMIT_DEG:
        return "FAIL 2°, PASS 5° rule", (200, 120, 0)
    return "FAIL", (200, 60, 30)


def panel(img, title, foot, colour, fh, fb):
    out = Image.new("RGB", (PW, HEAD + PH + FOOT), "white")
    out.paste(Image.fromarray(img), (0, HEAD))
    dr = ImageDraw.Draw(out)
    dr.text((10, 7), title, font=fb, fill=(11, 11, 11))
    dr.text((10, HEAD + PH + 6), foot, font=fh, fill=colour)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", choices=["cup060", "push4"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--freeze-start", type=float, default=0.5)
    ap.add_argument("--freeze-end", type=float, default=1.5)
    args = ap.parse_args()
    t0 = time.time()

    mot_path, mot_kw = find_policy("motor_only")
    mus_path, mus_kw = find_policy("muscles_motor")
    nominal = WristMotorEnv(cup_mass=0.30, **mot_kw)
    ctrls = [("Fixed plan (no feedback)", OpenLoopPlan(nominal), mot_kw),
             ("PD + gravity feedforward", PDController(nominal), mot_kw),
             ("RL motor only (PPO, seed 0)", policy(mot_path), mot_kw),
             ("RL muscles + motor (PPO, seed 0)", policy(mus_path), mus_kw)]

    fh, fb = font(FONT, 16), font(FONTB, 17)
    panels = []
    for name, ctrl, kw in ctrls:
        env = make_env(args.condition, kw)
        frames, err, final = rollout(env, ctrl)
        check = run_episode(make_env(args.condition, kw), ctrl, seed=SEED)["hold_max_error_deg"]
        v, col = verdict(err)
        print(f"{name:<34} hold error {err:6.2f} deg (run_episode {check:6.2f})  final {final:+6.1f} deg  {v}",
              flush=True)
        panels.append((name, frames, f"hold error {err:.1f}°, final {final:+.1f}° (target −15°): {v}", col))

    cond = ("0.6 kg cup (tuned and trained with 0.3 kg)" if args.condition == "cup060"
            else "0.3 kg cup + 4 N push down for 0.1 s")
    banner = f"MyoSuite hand, palm down, extensors at 8 %, wrist motor ≤ 1.5 Nm, {cond}"
    n = len(panels[0][1])
    order = [0] * int(args.freeze_start * 20) + list(range(n)) + [n - 1] * int(args.freeze_end * 20)
    grid = []
    for k in order:
        tiles = [panel(f[k], name, foot, col, fh, fb) for name, f, foot, col in panels]
        g = Image.new("RGB", (2 * PW, BANNER + 2 * (HEAD + PH + FOOT)), "white")
        dr = ImageDraw.Draw(g)
        dr.text((10, 4), banner, font=fh, fill=(11, 11, 11))
        dr.text((10, 23), f"t = {min(k, n - 1) * 0.01:.2f} s · 5× slow motion · hold from 0.7 s · muscle colour = activation (grey low, blue extensors, orange flexors)", font=fh,
                fill=(82, 81, 78))
        for i, tile in enumerate(tiles):
            g.paste(tile, ((i % 2) * PW, BANNER + (i // 2) * (HEAD + PH + FOOT)))
        grid.append(np.asarray(g))

    import imageio
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    imageio.mimsave(args.out, grid, fps=20, macro_block_size=8)
    print(f"wrote {args.out} ({len(grid)} frames, {time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
