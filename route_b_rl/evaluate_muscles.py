"""Evaluate the muscles + motor PPO policies against motor-only PPO, PD and the fixed plan
(Route B, MyoSuite MyoHand in MuJoCo, palm down, extensors at 8 % strength).

Muscles + motor: the policy sets the six wrist-muscle excitations and the motor torque and
tracks the MoBL-ARMS Moco wrist motion (env settings read from the run's config.json).
Motor-only controllers (best motor-only PPO seed, PD + gravity feedforward, plan without
feedback) keep the muscles at the fixed excitation 0.01 and track the minimum-jerk reference
(it differs from the Moco motion by less than 0.02 deg). The pass rules use the same target.

Conditions as in evaluate_motor.py (--cups, --pushes), --episodes episodes each, same episode
seeds for every controller. Reported: pass rates (2 deg and 5 deg rules), hold error, motor peak
and RMS torque, muscle effort (integral of the summed squared excitations of the six wrist
muscles). MyoSuite effort values are not comparable in absolute terms with Route A's K3.

Writes to --out: muscles_episodes.csv, muscles_summary.csv, muscles_summary.json and the deck
figure muscles_motor.png (angle, motor torque and the six activations, 0.3 kg cup, best seed).

Usage (wrist-myosuite env):
    MUJOCO_GL=egl python route_b_rl/evaluate_muscles.py --ppo-dir results/tmp/p4/ppo_muscles \
        --seeds 0 1 2 --motor-dir results/tmp/p4/ppo --motor-seeds 0 1 2 --out results/tmp/p4/eval
"""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from stable_baselines3 import PPO  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from baselines_motor import OpenLoopPlan, PDController  # noqa: E402
from evaluate_motor import (BLUE, GREEN, GRID, HOLD_START_S, INK2, ORANGE, PINK,  # noqa: E402
                            YELLOW, RandomPushEnv, best_seed)
from wrist_eval import run_episode  # noqa: E402
from wrist_motor_env import WRIST_MUSCLES, WristMotorEnv  # noqa: E402

DARKGREEN = "#008300"
CAPTION = "MyoSuite MyoHand, palm down, extensors 8 %, muscles + motor PPO"


def conditions(cups, pushes, push_dur, **kw):
    conds = {f"cup {m:.2f} kg": WristMotorEnv(cup_mass=m, **kw) for m in cups}
    for f in pushes:
        conds[f"push {f:g} N"] = RandomPushEnv(f, push_dur, (0.75, 0.85), cup_mass=0.30, **kw)
    return conds


def figure(tr, label, path):
    rc = {"font.family": "serif", "font.serif": ["Times New Roman", "Tinos", "DejaVu Serif"],
          "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white"}
    with plt.rc_context(rc):
        fig, axs = plt.subplots(3, 1, figsize=(6.4, 6.6), sharex=True)
        ax1, ax2, ax3 = axs
        ax1.axhspan(-17, -13, color=GREEN, alpha=0.10, lw=0)
        ax1.plot(tr["t"], tr["ref_deg"], color=INK2, ls="--", lw=1.2, label="reference (Moco, MoBL-ARMS)")
        ax1.plot(tr["t"], tr["q_deg"], color=BLUE, lw=1.8, label=label)
        ax1.set_ylabel("wrist angle (°)")
        ax1.legend(frameon=False, fontsize=8)
        ax1.set_title("Muscles + Motor Policy, 0.3 kg Cup:", loc="left", fontsize=11, fontweight="bold")
        ax2.plot(tr["t"], tr["tau"], color=ORANGE, lw=1.8)
        ax2.set_ylabel("motor torque (Nm)")
        cols = [BLUE, "#5fa0e8", "#0b4f9c", ORANGE, YELLOW, PINK]   # extensors blue, flexors warm
        for i, (m, c) in enumerate(zip(WRIST_MUSCLES, cols)):
            ax3.plot(tr["t"], tr["act"][:, i], color=c, lw=1.6, label=m)
        ax3.set_ylabel("muscle activation")
        ax3.set_ylim(-0.02, 1.02)
        ax3.legend(frameon=False, fontsize=7, ncol=6, loc="upper center")
        ax3.set_xlabel("time (s); grey = hold, green band = target ±2°")
        for ax in axs:
            ax.axvspan(HOLD_START_S, 1.0, color=GRID, alpha=0.6, lw=0)
            ax.grid(color=GRID, lw=0.6)
            for sp in ("top", "right"):
                ax.spines[sp].set_visible(False)
        fig.text(0.01, 0.01, CAPTION + " | first test episode", fontsize=7, color=INK2)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        fig.savefig(path, dpi=200)
        plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ppo-dir", default="results/tmp/p4/ppo_muscles")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--motor-dir", default="results/tmp/p4/ppo")
    ap.add_argument("--motor-seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--which", default="final_model", choices=["best_model", "final_model"])
    ap.add_argument("--episodes", type=int, default=20)
    ap.add_argument("--cups", type=float, nargs="+", default=[0.30, 0.45, 0.60, 0.90, 1.20])
    ap.add_argument("--pushes", type=float, nargs="+", default=[4.0, 8.0, 12.0, 16.0])
    ap.add_argument("--push-dur", type=float, default=0.1)
    ap.add_argument("--out", default="results/tmp/p4/eval")
    args = ap.parse_args()
    root, mroot, out = Path(args.ppo_dir), Path(args.motor_dir), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    mus_kw = json.loads((root / f"seed{args.seeds[0]}" / "config.json").read_text())["env_kwargs"]
    mus_kw.pop("cup_mass", None)
    mot_kw = json.loads((mroot / f"seed{args.motor_seeds[0]}" / "config.json").read_text())["env_kwargs"]
    mot_kw.pop("cup_mass", None)
    mus_conds = conditions(args.cups, args.pushes, args.push_dur, **mus_kw)
    mot_conds = conditions(args.cups, args.pushes, args.push_dur, **mot_kw)

    bs_mus, sc_mus = best_seed(root, args.seeds)
    bs_mot, sc_mot = best_seed(mroot, args.motor_seeds)
    nominal = mot_conds["cup 0.30 kg"]
    ctrls = [(f"RL muscles+motor seed {s}", PPO.load(root / f"seed{s}" / args.which, device="cpu"),
              mus_conds) for s in args.seeds]
    ctrls += [(f"RL motor-only seed {bs_mot}",
               PPO.load(mroot / f"seed{bs_mot}" / args.which, device="cpu"), mot_conds),
              ("PD + gravity feedforward", PDController(nominal), mot_conds),
              ("plan without feedback", OpenLoopPlan(nominal), mot_conds)]

    rows, traces = [], {}
    for name, ctrl, conds in ctrls:
        for c, env in conds.items():
            for i in range(args.episodes):
                m, tr = run_episode(env, ctrl, seed=50_000 + i, record=True)
                rows.append({"controller": name, "condition": c, "episode": i, **m})
                if i == 0:
                    traces[(name, c)] = tr
    ep = pd.DataFrame(rows)
    ep.to_csv(out / "muscles_episodes.csv", index=False)
    agg = {"pass_2deg": "mean", "pass_5deg": "mean", "hold_max_error_deg": ["mean", "max"],
           "tau_peak_Nm": ["mean", "max"], "tau_rms_Nm": "mean", "muscle_effort": "mean",
           "track_rms_deg": "mean"}
    summ = ep.groupby(["controller", "condition"], sort=False).agg(agg)
    summ.columns = ["_".join(c) for c in summ.columns]
    summ.to_csv(out / "muscles_summary.csv")
    mus_all = ep[ep.controller.str.startswith("RL muscles")].groupby("condition", sort=False).agg(agg)
    mus_all.columns = ["_".join(c) for c in mus_all.columns]
    summary = {"model": "MyoSuite MyoHand (MuJoCo), palm down, extensors 8 %",
               "muscles_motor_env": mus_kw, "motor_only_env": mot_kw,
               "best_seed_muscles_motor": bs_mus, "seed_scores_muscles_motor": sc_mus,
               "best_seed_motor_only": bs_mot, "seed_scores_motor_only": sc_mot,
               "episodes": args.episodes, "push_duration_s": args.push_dur,
               "muscle_effort": "integral of summed squared excitations of ECRL, ECRB, ECU, FCR, FCU, PL; "
                                "motor-only controllers keep all six at 0.01. Not comparable in absolute "
                                "terms with Route A K3 (different model and task details).",
               "per_controller": summ.reset_index().to_dict(orient="records"),
               "muscles_motor_all_seeds_pooled": mus_all.reset_index().to_dict(orient="records")}
    (out / "muscles_summary.json").write_text(json.dumps(summary, indent=2, default=float))
    with pd.option_context("display.width", 220, "display.max_columns", 20, "display.max_rows", 200):
        print(summ[["pass_2deg_mean", "pass_5deg_mean", "hold_max_error_deg_mean", "tau_peak_Nm_max",
                    "tau_rms_Nm_mean", "muscle_effort_mean"]].round(3))
    best = f"RL muscles+motor seed {bs_mus}"
    figure(traces[(best, "cup 0.30 kg")], f"RL muscles + motor (seed {bs_mus})", out / "muscles_motor.png")


if __name__ == "__main__":
    main()
