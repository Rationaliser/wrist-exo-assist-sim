"""Controllers without learning for the motor-only wrist task (Route B, MyoSuite MyoHand).

OpenLoopPlan  The "plan without feedback" of the K4 protocol: the motor torque that makes the
              nominal case (0.3 kg cup, extensors at 8 %, muscles at the fixed excitation) follow
              the reference exactly, from inverse dynamics (mujoco.mj_inverse) along the
              minimum-jerk move and hold. It is replayed by time, ignoring the measured angle.
PDController  Classical feedback: tau = tau_static(q) + Kp (q_ref - q) + Kd (qd_ref - qd), where
              tau_static(q) holds the nominal hand, cup and resting muscles still at angle q
              (gravity and muscle feedforward for the 0.3 kg cup). Gains Kp = 20 Nm/rad,
              Kd = 0.1 Nm s/rad, chosen by hand from the tuning table below on the nominal case
              only (Kp = 40 tracks slightly better but is close to the limit for a 100 Hz loop).

Both act on the observation vector of WristMotorEnv and return an action in [-1, 1].
"""
import mujoco
import numpy as np

from wrist_motor_env import min_jerk_reference


def required_torque(env, t, q=None, qd=None, qdd=None):
    """Motor torque (Nm) that gives acceleration qdd at (q, qd) in env's current model, with
    muscles at the fixed excitation (activation at steady state). Defaults: the reference."""
    m = env.model
    d = mujoco.MjData(m)
    if q is None:
        q, qd = min_jerk_reference(t, env.start_deg, env.end_deg, env.move_s)
        eps = 1e-4
        _, qd_p = min_jerk_reference(t + eps, env.start_deg, env.end_deg, env.move_s)
        _, qd_m = min_jerk_reference(max(t - eps, 0.0), env.start_deg, env.end_deg, env.move_s)
        qdd = (qd_p - qd_m) / (t + eps - max(t - eps, 0.0))
    d.qpos[:] = env._qpos0
    d.qpos[env.qadr] = q
    d.qvel[:] = 0
    d.qvel[env.dadr] = qd
    d.act[:] = env.excitation
    d.ctrl[:] = 0
    d.ctrl[env.muscles] = env.excitation
    mujoco.mj_forward(m, d)
    muscle = d.qfrc_actuator[env.dadr]
    d.qacc[:] = 0
    d.qacc[env.dadr] = qdd
    mujoco.mj_inverse(m, d)
    return float(d.qfrc_inverse[env.dadr] - muscle)


class OpenLoopPlan:
    name = "open-loop plan"

    def __init__(self, nominal_env):
        e = nominal_env
        self.n, self.dt, self.limit = e.n_steps, e.dt, e.motor_limit
        # torque at the middle of each control interval (zero-order hold)
        self.tau = np.array([required_torque(e, (k + 0.5) * self.dt) for k in range(self.n)])
        self.tau_clipped = np.clip(self.tau, -self.limit, self.limit)

    def __call__(self, obs):
        k = int(round(float(obs[6]) * self.n))
        k = min(max(k, 0), self.n - 1)
        return np.array([self.tau_clipped[k] / self.limit])


class PDController:
    name = "PD + gravity feedforward"

    def __init__(self, nominal_env, kp=20.0, kd=0.1):
        e = nominal_env
        self.kp, self.kd, self.limit = kp, kd, e.motor_limit
        self.q_grid = np.radians(np.linspace(-45, 45, 91))
        self.tau_grid = np.array([required_torque(e, 0.0, q, 0.0, 0.0) for q in self.q_grid])

    def __call__(self, obs):
        err, derr, q = float(obs[0]), float(obs[1]), float(obs[2])
        tau = np.interp(q, self.q_grid, self.tau_grid) - self.kp * err - self.kd * derr
        return np.array([np.clip(tau / self.limit, -1.0, 1.0)])


def tune_pd(env, run_episode, gains, seeds=range(5)):
    """Nominal-case tuning table: (kp, kd) -> mean hold error, track RMS, peak torque."""
    out = []
    for kp, kd in gains:
        pd = PDController(env, kp, kd)
        ms = [run_episode(env, pd, seed=900 + s) for s in seeds]
        out.append({"kp": kp, "kd": kd,
                    "hold_err_deg": float(np.mean([m["hold_max_error_deg"] for m in ms])),
                    "track_rms_deg": float(np.mean([m["track_rms_deg"] for m in ms])),
                    "tau_peak_Nm": float(np.mean([m["tau_peak_Nm"] for m in ms])),
                    "tau_rms_Nm": float(np.mean([m["tau_rms_Nm"] for m in ms]))})
    return out


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from wrist_eval import run_episode
    from wrist_motor_env import WristMotorEnv
    env = WristMotorEnv(motor_limit=1.5)
    plan = OpenLoopPlan(env)
    print(f"open-loop plan: peak {np.abs(plan.tau).max():.3f} Nm, hold {plan.tau[-1]:.3f} Nm")
    env.start_jitter = 0.0
    print("plan replay, exact start:", run_episode(env, plan, seed=1))
    env.start_jitter = 2.0
    for row in tune_pd(env, run_episode, [(kp, kd) for kp in (3, 5, 10, 20, 40) for kd in (0.0, 0.05, 0.1, 0.2)]):
        print(row)
