"""Train PPO (Stable-Baselines3) on the wrist task (route_b_rl/wrist_motor_env.py).

Default: motor-only (policy sets the motor torque). --action muscles+motor adds the six wrist
muscle excitations; --reference results/baseline_solution.sto tracks the MoBL-ARMS Moco motion.

Saves to <out>/seed<k>/: final_model, best_model (best mean evaluation return), checkpoints/
(every --ckpt-every steps), log_<start step>/progress.csv (SB3 logger) and eval.csv
(deterministic evaluation every --eval-every steps: pass rates with the 2 deg and 5 deg rules,
hold error, peak and RMS motor torque).

Light on memory: the environments run in the training process (DummyVecEnv), not in one
subprocess each (8 subprocesses of about 600 MB each ran the 7 GB laptop out of memory). If a run
is interrupted, starting it again with the same arguments resumes from the latest checkpoint.
Training stops (after saving a checkpoint) when available memory drops below --min-free-mb.

Usage (wrist-myosuite env):
    python route_b_rl/train_ppo_motor.py --seed 0 --steps 2000000 --n-envs 4 \
        --out results/tmp/p4/ppo
"""
import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.logger import configure
from stable_baselines3.common.callbacks import CallbackList, CheckpointCallback
from stable_baselines3.common.vec_env import DummyVecEnv, VecMonitor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wrist_eval import run_episode  # noqa: E402
from wrist_motor_env import WristMotorEnv  # noqa: E402


def make_env(rank, seed, env_kwargs):
    def _f():
        return WristMotorEnv(seed=seed * 1000 + rank, **env_kwargs)
    return _f


def mem_available_mb():
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024
    return float("inf")


class MemoryGuard(BaseCallback):
    """Save a checkpoint and stop training when available memory gets low."""

    def __init__(self, min_free_mb, ckpt_dir):
        super().__init__()
        self.min_free_mb, self.ckpt_dir = min_free_mb, ckpt_dir

    def _on_step(self):
        if self.n_calls % 500 == 0 and mem_available_mb() < self.min_free_mb:
            self.model.save(self.ckpt_dir / f"ppo_{self.num_timesteps}_steps")
            print(f"[memory] available {mem_available_mb():.0f} MB < {self.min_free_mb} MB: "
                  f"checkpoint saved, stopping at {self.num_timesteps} steps", flush=True)
            return False
        return True


class EvalCallback(BaseCallback):
    def __init__(self, env_kwargs, every, n_episodes, path, start=0):
        super().__init__()
        self.env = WristMotorEnv(seed=12345, **env_kwargs)
        self.every, self.n, self.path = every, n_episodes, path
        self.next = (start // every + 1) * every if start else 0
        self.t0 = time.time()
        self.best = -np.inf
        if start and path.exists():
            import pandas as pd
            self.best = float(pd.read_csv(path).return_mean.max())

    def _on_step(self):
        if self.num_timesteps >= self.next:
            self.next += self.every
            ms = [run_episode(self.env, self.model, seed=10_000 + i) for i in range(self.n)]
            row = {"timesteps": self.num_timesteps, "wall_s": round(time.time() - self.t0, 1),
                   "mem_available_mb": round(mem_available_mb()),
                   "return_mean": np.mean([m["return"] for m in ms]),
                   "pass_2deg": np.mean([m["pass_2deg"] for m in ms]),
                   "pass_5deg": np.mean([m["pass_5deg"] for m in ms]),
                   "hold_err_mean_deg": np.mean([m["hold_max_error_deg"] for m in ms]),
                   "tau_peak_mean_Nm": np.mean([m["tau_peak_Nm"] for m in ms]),
                   "tau_rms_mean_Nm": np.mean([m["tau_rms_Nm"] for m in ms])}
            new = not self.path.exists()
            with open(self.path, "a", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(row))
                if new:
                    w.writeheader()
                w.writerow(row)
            if row["return_mean"] > self.best:
                self.best = row["return_mean"]
                self.model.save(self.path.parent / "best_model")
            print(f"[eval] {row}", flush=True)
        return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--steps", type=int, default=2_000_000)
    ap.add_argument("--n-envs", type=int, default=4)
    ap.add_argument("--n-steps", type=int, default=512, help="roll-out length per env per update")
    ap.add_argument("--threads", type=int, default=2, help="torch threads")
    ap.add_argument("--ckpt-every", type=int, default=100_000)
    ap.add_argument("--min-free-mb", type=float, default=1500)
    ap.add_argument("--motor-limit", type=float, default=1.5, help="Nm")
    ap.add_argument("--action", default="motor", choices=["motor", "muscles+motor"])
    ap.add_argument("--effort", default="default", choices=["default", "moco"],
                    help="moco: penalise summed squared controls as Moco's K2 objective does")
    ap.add_argument("--w-effort", type=float, default=0.5)
    ap.add_argument("--reference", default="min-jerk",
                    help='"min-jerk" or a Moco solution .sto, e.g. results/baseline_solution.sto')
    ap.add_argument("--eval-every", type=int, default=50_000)
    ap.add_argument("--eval-episodes", type=int, default=10)
    ap.add_argument("--strength", type=float, default=0.08)
    ap.add_argument("--cup-mass", type=float, default=0.3)
    ap.add_argument("--out", default="results/tmp/p4/ppo")
    args = ap.parse_args()
    torch.set_num_threads(args.threads)
    out = Path(args.out) / f"seed{args.seed}"
    ckpt_dir = out / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    env_kwargs = {"extensor_strength": args.strength, "cup_mass": args.cup_mass,
                  "motor_limit": args.motor_limit}
    if args.action != "motor":
        env_kwargs["action"] = args.action
    if args.effort != "default":
        env_kwargs.update(effort=args.effort, w_effort=args.w_effort)
    if args.reference != "min-jerk":
        env_kwargs["reference"] = str(Path(args.reference).resolve())
    cfg_path = out / "config.json"
    if cfg_path.exists():
        old = json.loads(cfg_path.read_text())["env_kwargs"]
        if old != env_kwargs:
            raise SystemExit(f"existing run in {out} used {old}; refusing to resume with {env_kwargs}")
    cfg_path.write_text(json.dumps({**vars(args), "env_kwargs": env_kwargs}, indent=2))

    venv = VecMonitor(DummyVecEnv([make_env(i, args.seed, env_kwargs) for i in range(args.n_envs)]))
    ckpts = sorted(ckpt_dir.glob("ppo_*_steps.zip"), key=lambda p: int(p.stem.split("_")[1]))
    if ckpts:
        model = PPO.load(ckpts[-1], env=venv, device="cpu")
        start = model.num_timesteps
        print(f"resuming from {ckpts[-1].name} at {start} steps", flush=True)
    else:
        model = PPO("MlpPolicy", venv, n_steps=args.n_steps, batch_size=256, n_epochs=10,
                    learning_rate=3e-4, gamma=0.99, gae_lambda=0.95, clip_range=0.2, ent_coef=0.0,
                    policy_kwargs={"net_arch": [64, 64], "log_std_init": -1.0},
                    seed=args.seed, device="cpu", verbose=0)
        start = 0
    if start >= args.steps:
        print("already trained", flush=True)
    else:
        model.set_logger(configure(str(out / f"log_{start}"), ["csv"]))
        cbs = CallbackList([
            EvalCallback(env_kwargs, args.eval_every, args.eval_episodes, out / "eval.csv", start),
            CheckpointCallback(max(args.ckpt_every // args.n_envs, 1), str(ckpt_dir), name_prefix="ppo"),
            MemoryGuard(args.min_free_mb, ckpt_dir)])
        t0 = time.time()
        model.learn(total_timesteps=args.steps - start, callback=cbs, reset_num_timesteps=False)
        dt = time.time() - t0
        done = model.num_timesteps - start
        if model.num_timesteps >= args.steps:
            model.save(out / "final_model")
        with open(out / "timing.csv", "a") as f:
            f.write(f"{start},{model.num_timesteps},{dt:.1f},{done / dt:.1f}\n")
        print(f"trained {done} steps in {dt:.0f} s ({done / dt:.0f} steps/s), "
              f"now at {model.num_timesteps}", flush=True)
    venv.close()


if __name__ == "__main__":
    os.environ.setdefault("MUJOCO_GL", "egl")
    main()
