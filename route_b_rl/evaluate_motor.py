"""Evaluate the motor-only controllers (Route B, MyoSuite MyoHand in MuJoCo) under disturbances.

Controllers: PPO policies (one per seed, deterministic), the open-loop inverse-dynamics plan,
the PD controller with gravity feedforward (route_b_rl/baselines_motor.py) and, as a check,
the motor switched off.
Conditions (extensors at 8 % strength, muscles at the fixed excitation 0.01):
  cup 0.30 kg (training/nominal), cup 0.45 kg (+50 %), cup 0.60 kg (+100 %),
  push: cup 0.30 kg plus a downward force on the cup during the hold (default 4 N for 0.1 s,
  starting at a random time between 0.75 and 0.85 s).
--cups and --pushes extend these lists (e.g. heavier cups and stronger pushes, to find where
each controller fails).
Each controller runs --episodes episodes per condition; episodes differ in the random start
angle (+/-2 deg) and, for the push, its start time. The same episode seeds are used for every
controller.

Writes to --out: episodes.csv, summary.csv (per controller and condition), summary.json,
traces.npz, angle_cup060.png (angle and torque vs time, three controllers, 0.6 kg cup),
ppo_conditions.png (best PPO seed, all conditions), the deck figures learning_curves.png and
angle_06kg.png (200 dpi, serif) and optionally ppo_cup030.mp4.

Usage (wrist-myosuite env):
    MUJOCO_GL=egl python route_b_rl/evaluate_motor.py --ppo-dir results/tmp/p4/ppo \
        --seeds 0 --out results/tmp/p4/eval --video
"""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
import matplotlib  # noqa: E402
import matplotlib.ticker  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from stable_baselines3 import PPO  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from baselines_motor import OpenLoopPlan, PDController  # noqa: E402
from wrist_eval import HOLD_START_S, run_episode  # noqa: E402
from wrist_motor_env import WristMotorEnv  # noqa: E402

BLUE, ORANGE, GREEN, YELLOW, PINK = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
STAMP = "MyoSuite MyoHand (MuJoCo) | motor-only | extensors 8 %, muscles at 0.01 excitation"


class RandomPushEnv(WristMotorEnv):
    """Downward push on the cup; the start time is drawn at every reset."""

    def __init__(self, force_n, dur, t_range, **kw):
        super().__init__(**kw)
        self._push_cfg = (force_n, dur, t_range)

    def reset(self, *, seed=None, options=None):
        obs, info = super().reset(seed=seed, options=options)
        f, dur, (a, b) = self._push_cfg
        self.push = {"force_N": f, "dur": dur, "t0": float(self._rng.uniform(a, b))}
        return obs, info


def make_conditions(args, base):
    conds = {f"cup {m:.2f} kg": WristMotorEnv(cup_mass=m, **base) for m in args.cups}
    for f in args.pushes:
        conds[f"push {f:g} N"] = RandomPushEnv(f, args.push_dur, (0.75, 0.85), cup_mass=0.30, **base)
    return conds


def style(ax):
    ax.axvspan(HOLD_START_S, 1.0, color=GRID, alpha=0.6, lw=0)
    ax.grid(color=GRID, lw=0.6)
    ax.tick_params(colors=INK2, labelsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def two_panel(traces, labels, colors, title, path):
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.3, 5.4), sharex=True)
    tr0 = traces[0]
    ax1.plot(tr0["t"], tr0["ref_deg"], color=INK2, ls="--", lw=1.2, label="reference")
    ax1.axhspan(-17, -13, color=GREEN, alpha=0.10, lw=0)
    for tr, lab, col in zip(traces, labels, colors):
        ax1.plot(tr["t"], tr["q_deg"], color=col, lw=1.6, label=lab)
        ax2.plot(tr["t"], tr["tau"], color=col, lw=1.6, label=lab)
    style(ax1)
    style(ax2)
    ax1.set_ylabel("wrist angle (deg, + = flexion)", color=INK, fontsize=9)
    ax2.set_ylabel("motor torque (Nm, - = extending)", color=INK, fontsize=9)
    ax2.set_xlabel("time (s); grey = hold, green band = target +/-2 deg", color=INK, fontsize=9)
    ax1.legend(frameon=False, fontsize=8)
    fig.text(0.01, 0.995, f"{STAMP} | {title}", fontsize=6.5, color=INK2, va="top")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=300)
    plt.close(fig)


DECK_CAPTION = "MyoSuite MyoHand, palm down, extensors 8 %, motor-only PPO"


def deck_figures(root, seeds, traces, best, plan_name, pd_name, out):
    """P4 deck figures: 200 dpi, white background, Times-like serif (Tinos is metric-compatible
    with Times New Roman), model named in a small caption."""
    rc = {"font.family": "serif", "font.serif": ["Times New Roman", "Tinos", "DejaVu Serif"],
          "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white"}
    with plt.rc_context(rc):
        # learning curves: hold error and pass rate (2 deg rule) vs training steps, every seed
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.0, 3.2))
        cols = [BLUE, ORANGE, GREEN, YELLOW, PINK]
        for col, s in zip(cols, seeds):
            ev = pd.read_csv(root / f"seed{s}" / "eval.csv")
            ax1.plot(ev.timesteps / 1e6, ev.hold_err_mean_deg, color=col, lw=1.6, label=f"seed {s}")
            ax2.plot(ev.timesteps / 1e6, 100 * ev.pass_2deg, color=col, lw=1.6, label=f"seed {s}")
        ax1.set_yscale("log")
        ax1.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter("%g"))
        ax1.axhline(2.0, color=INK2, ls="--", lw=1.0)
        ax1.text(ax1.get_xlim()[1], 2.0, " 2 deg rule", color=INK2, fontsize=8, va="bottom", ha="right")
        ax1.set_ylabel("hold error (deg, log scale)")
        ax2.set_ylabel("episodes passing 2 deg rule (%)")
        ax2.set_ylim(-5, 105)
        for ax in (ax1, ax2):
            ax.set_xlabel("training steps (millions)")
            ax.grid(color=GRID, lw=0.6)
            for sp in ("top", "right"):
                ax.spines[sp].set_visible(False)
        ax2.legend(frameon=False, fontsize=8, loc="lower right")
        fig.text(0.01, 0.01, DECK_CAPTION + " | 10 evaluation episodes per point, 0.3 kg cup",
                 fontsize=7, color=INK2)
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        fig.savefig(out / "learning_curves.png", dpi=200)
        plt.close(fig)

        # angle vs time, 0.6 kg cup, three controllers and the reference
        fig, ax = plt.subplots(figsize=(6.4, 3.6))
        tr0 = traces[(best, "cup 0.60 kg")]
        ax.axvspan(HOLD_START_S, 1.0, color=GRID, alpha=0.6, lw=0)
        ax.axhspan(-17, -13, color=GREEN, alpha=0.10, lw=0)
        ax.plot(tr0["t"], tr0["ref_deg"], color=INK2, ls="--", lw=1.2, label="reference")
        for n, lab, col in ((best, f"RL (PPO, {best.split()[-2]} {best.split()[-1]})", BLUE),
                            (plan_name, "plan without feedback", ORANGE),
                            (pd_name, "PD + gravity feedforward", GREEN)):
            tr = traces[(n, "cup 0.60 kg")]
            ax.plot(tr["t"], tr["q_deg"], color=col, lw=1.8, label=lab)
        ax.set_xlabel("time (s); grey = hold, green band = target \u00b12\u00b0")
        ax.set_ylabel("wrist angle (\u00b0, + = flexion)")
        ax.set_title("Cup 0.6 kg (+100 %):", loc="left", fontsize=11, fontweight="bold")
        ax.grid(color=GRID, lw=0.6)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.legend(frameon=False, fontsize=8)
        fig.text(0.01, 0.01, DECK_CAPTION + " | first test episode", fontsize=7, color=INK2)
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        fig.savefig(out / "angle_06kg.png", dpi=200)
        plt.close(fig)


def save_video(env, ctrl, path, seed):
    import imageio
    renderer = mujoco.Renderer(env.model, 480, 640)
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = env.info["wrist_axis_world"] + 0.06 * env.info["distal"] + np.array([0, 0, -0.03])
    cam.distance, cam.azimuth, cam.elevation = 0.55, 180.0, -5.0
    frames = []
    obs, _ = env.reset(seed=seed)
    renderer.update_scene(env.data, camera=cam)
    frames.append(renderer.render())
    done = False
    while not done:
        a, _ = ctrl.predict(obs, deterministic=True)
        obs, _, te, tr, _ = env.step(a)
        done = te or tr
        renderer.update_scene(env.data, camera=cam)
        frames.append(renderer.render())
    renderer.close()
    # 100 control steps per simulated second, written at 20 fps = 5x slow motion
    imageio.mimsave(path, frames, fps=20, macro_block_size=8)


def best_seed(root, seeds):
    """Seed with the best final evaluation return in the training log (nominal condition only,
    so the test conditions play no part in the choice)."""
    scores = {}
    for s in seeds:
        ev = pd.read_csv(root / f"seed{s}" / "eval.csv")
        scores[s] = float(ev.return_mean.iloc[-3:].mean())
    return max(scores, key=scores.get), scores


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ppo-dir", default="results/tmp/p4/ppo")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0])
    ap.add_argument("--which", default="final_model", choices=["best_model", "final_model"])
    ap.add_argument("--episodes", type=int, default=20)
    ap.add_argument("--cups", type=float, nargs="+", default=[0.30, 0.45, 0.60],
                    help="cup masses (kg); 0.30 and 0.60 are needed for the figures")
    ap.add_argument("--pushes", type=float, nargs="+", default=[4.0], help="push forces (N)")
    ap.add_argument("--push-dur", type=float, default=0.1)
    ap.add_argument("--out", default="results/tmp/p4/eval")
    ap.add_argument("--video", action="store_true")
    args = ap.parse_args()
    root, out = Path(args.ppo_dir), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    env_kwargs = json.loads((root / f"seed{args.seeds[0]}" / "config.json").read_text())["env_kwargs"]
    base = {"extensor_strength": env_kwargs["extensor_strength"],
            "motor_limit": env_kwargs["motor_limit"]}
    conds = make_conditions(args, base)
    nominal = conds["cup 0.30 kg"]
    gravity = {c: {f"{a:+.0f}deg": e.gravity_torque(a) for a in (30, 0, -15)} for c, e in conds.items()}

    plan, pdc = OpenLoopPlan(nominal), PDController(nominal)
    controllers = {f"PPO seed {s}": PPO.load(root / f"seed{s}" / args.which, device="cpu")
                   for s in args.seeds}
    controllers.update({plan.name: plan, pdc.name: pdc,
                        "motor off": lambda obs: np.zeros(1)})
    bs, scores = best_seed(root, args.seeds)

    rows, traces = [], {}
    for cn, ctrl in controllers.items():
        for c, env in conds.items():
            for i in range(args.episodes):
                m, tr = run_episode(env, ctrl, seed=50_000 + i, record=True)
                rows.append({"controller": cn, "condition": c, "episode": i, **m})
                if i == 0:
                    traces[(cn, c)] = tr
    ep = pd.DataFrame(rows)
    ep.to_csv(out / "episodes.csv", index=False)
    agg = {"pass_2deg": "mean", "pass_5deg": "mean", "hold_max_error_deg": ["mean", "max"],
           "tau_peak_Nm": ["mean", "max"], "tau_rms_Nm": "mean", "tau_hold_mean_Nm": "mean",
           "track_rms_deg": "mean"}
    summ = ep.groupby(["controller", "condition"], sort=False).agg(agg)
    summ.columns = ["_".join(c) for c in summ.columns]
    summ.to_csv(out / "summary.csv")
    ppo_all = ep[ep.controller.str.startswith("PPO")].groupby("condition", sort=False).agg(agg)
    ppo_all.columns = ["_".join(c) for c in ppo_all.columns]
    summary = {"model": "MyoSuite MyoHand (MuJoCo), motor-only", "policy_file": args.which,
               "seeds": args.seeds, "best_seed": bs, "best_seed_scores_training_eval": scores,
               "episodes_per_controller_and_condition": args.episodes, "env": env_kwargs,
               "muscle_excitation": 0.01,
               "push": {"force_N": args.pushes, "duration_s": args.push_dur,
                        "start_s": [0.75, 0.85], "direction": "down, on the cup"},
               "open_loop_plan_peak_Nm": float(np.abs(plan.tau).max()),
               "open_loop_plan_hold_Nm": float(plan.tau[-1]),
               "pd_gains": {"kp_Nm_per_rad": pdc.kp, "kd_Nm_s_per_rad": pdc.kd},
               "gravity_torque_Nm": gravity,
               "per_controller": summ.reset_index().to_dict(orient="records"),
               "ppo_all_seeds_pooled": ppo_all.reset_index().to_dict(orient="records")}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
    np.savez(out / "traces.npz", **{f"{cn}|{c}|{k}": v for (cn, c), tr in traces.items()
                                    for k, v in tr.items()})
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(summ[["pass_2deg_mean", "pass_5deg_mean", "hold_max_error_deg_mean",
                    "hold_max_error_deg_max", "tau_peak_Nm_max", "tau_rms_Nm_mean"]].round(3))

    best = f"PPO seed {bs}"
    names = [best, plan.name, pdc.name]
    two_panel([traces[(n, "cup 0.60 kg")] for n in names], names, [BLUE, ORANGE, GREEN],
              "cup 0.60 kg (+100 %), first test episode", out / "angle_cup060.png")
    shown = [c for c in conds if c in ("cup 0.30 kg", "cup 0.45 kg", "cup 0.60 kg")] + \
        [c for c in conds if c.startswith("push")][:1]
    two_panel([traces[(best, c)] for c in shown], shown, [BLUE, ORANGE, GREEN, YELLOW],
              f"{best}, first test episode per condition", out / "ppo_conditions.png")

    deck_figures(root, args.seeds, traces, best, plan.name, pdc.name, out)

    if args.video:
        ok = ep[(ep.controller == best) & (ep.condition == "cup 0.30 kg") & ep.pass_2deg]
        if not ok.empty:
            save_video(nominal, controllers[best], out / "ppo_cup030.mp4",
                       seed=50_000 + int(ok.episode.iloc[0]))
            print("video written")
        else:
            print("no successful episode for the video")


if __name__ == "__main__":
    main()
