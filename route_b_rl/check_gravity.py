"""Gravity torque on the MyoSuite wrist 'flexion' joint (myoHandObjHoldFixed-v0).

MuJoCo: M qacc + qfrc_bias = applied forces, so with zero velocity the generalized gravity
torque is -qfrc_bias. On 'flexion', + = flexion (FCR/FCU/PL have positive moment arms), so a
positive gravity torque means gravity drops the hand into flexion (wrist drop, palm-down load).

The free object is a separate body and does not load the wrist here; only the hand segments do.

Usage (wrist-myosuite env):
    MUJOCO_GL=egl python route_b_rl/check_gravity.py [--pro-sup-deg ...]
"""
import argparse
import os

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
import myosuite  # noqa: E402,F401
from myosuite.utils import gym  # noqa: E402


def jadr(m, name):
    jid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, name)
    return jid, m.jnt_qposadr[jid], m.jnt_dofadr[jid]


def gravity_torque(m, d, q0, settings):
    d.qpos[:] = q0
    for name, deg in settings.items():
        d.qpos[jadr(m, name)[1]] = np.radians(deg)
    d.qvel[:] = 0
    mujoco.mj_forward(m, d)
    return -d.qfrc_bias[jadr(m, "flexion")[2]]


def palm_normal(m, d):
    """Unit vector from the back of the hand to the palm: in the MyoHand model the flexors pass
    the palmar side, so take the direction in which positive flexion moves the fingertips."""
    tip = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "midph3")
    p0 = d.xpos[tip].copy()
    q0 = d.qpos.copy()
    d.qpos[jadr(m, "flexion")[1]] += 0.01
    mujoco.mj_kinematics(m, d)
    v = d.xpos[tip] - p0
    d.qpos[:] = q0
    mujoco.mj_kinematics(m, d)
    return v / np.linalg.norm(v)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pro-sup-deg", type=float, nargs="*", default=None)
    args = ap.parse_args()
    env = gym.make("myoHandObjHoldFixed-v0")
    env.reset(seed=0)
    u = env.unwrapped
    m, d = u.model, u.data
    q0 = d.qpos.copy()
    ps0 = np.degrees(q0[jadr(m, "pro_sup")[1]])
    print(f"gravity {m.opt.gravity}, reset pro_sup {ps0:.1f} deg, deviation "
          f"{np.degrees(q0[jadr(m, 'deviation')[1]]):.1f} deg, flexion {np.degrees(q0[jadr(m, 'flexion')[1]]):.1f} deg")
    pro_sups = args.pro_sup_deg if args.pro_sup_deg is not None else [ps0, -45, 0, 45, 90]
    for ps in pro_sups:
        tag = " (reset)" if ps == ps0 else ""
        out = []
        for fl in (30.0, 0.0, -15.0):
            tau = gravity_torque(m, d, q0, {"pro_sup": ps, "flexion": fl})
            out.append(f"flex {fl:+5.0f}: {tau:+.4f} Nm")
        gravity_torque(m, d, q0, {"pro_sup": ps, "flexion": 0.0})
        n = palm_normal(m, d)
        print(f"pro_sup {ps:+6.1f}{tag}: " + ", ".join(out) + f"  | palm-side direction {np.round(n, 2)}")


if __name__ == "__main__":
    main()
