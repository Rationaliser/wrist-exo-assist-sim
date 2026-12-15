"""Episode roll-out and pass rules for the MuJoCo wrist task (Route B).

Pass rules, as in Route A (K1) and the K4 protocol:
* hold error = largest |wrist angle - target| for t >= 0.7 s (the hold), in degrees;
* K1 rule: hold error <= 2 deg;  K4 rule: hold error <= 5 deg (the cup is fixed to the hand,
  so "cup not dropped" always holds here).
"""
import numpy as np

HOLD_START_S = 0.7
K1_LIMIT_DEG = 2.0
K4_LIMIT_DEG = 5.0


def run_episode(env, policy=None, seed=None, deterministic=True, record=False, frames=None):
    """policy: SB3 model (or callable obs -> action). Returns metrics (and a trace if record)."""
    obs, _ = env.reset(seed=seed)
    trace = {k: [] for k in ("t", "q_deg", "ref_deg", "tau", "reward", "exc2", "act")}
    done = False
    while not done:
        if policy is None:
            action = np.zeros(env.action_space.shape)
        elif hasattr(policy, "predict"):
            action, _ = policy.predict(obs, deterministic=deterministic)
        else:
            action = policy(obs)
        obs, r, term, trunc, info = env.step(action)
        done = term or trunc
        for k in ("t", "q_deg", "ref_deg", "tau", "exc2", "act"):
            trace[k].append(info.get(k, np.nan))
        trace["reward"].append(r)
        if frames is not None:
            frames.append(env.render())
    tr = {k: np.asarray(v) for k, v in trace.items()}
    hold = tr["t"] >= HOLD_START_S - 1e-9
    hold_err = float(np.max(np.abs(tr["q_deg"][hold] - env.end_deg)))
    m = {"hold_max_error_deg": hold_err,
         "pass_2deg": hold_err <= K1_LIMIT_DEG,
         "pass_5deg": hold_err <= K4_LIMIT_DEG,
         "tau_peak_Nm": float(np.max(np.abs(tr["tau"]))),
         "tau_rms_Nm": float(np.sqrt(np.mean(tr["tau"] ** 2))),
         "tau_hold_mean_Nm": float(np.mean(tr["tau"][hold])),
         "track_rms_deg": float(np.sqrt(np.mean((tr["q_deg"] - tr["ref_deg"]) ** 2))),
         "final_deg": float(tr["q_deg"][-1]),
         # muscle effort: integral of the summed squared excitations of the six wrist muscles
         "muscle_effort": float(np.sum(tr["exc2"]) * (tr["t"][1] - tr["t"][0])),
         "return": float(np.sum(tr["reward"]))}
    return (m, tr) if record else m
