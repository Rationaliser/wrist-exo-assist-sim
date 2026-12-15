"""Wrist cup lift-and-hold in MuJoCo (MyoSuite MyoHand), with an ideal wrist motor.

The model is the MyoHand of MyoSuite's ``myoHandObjHoldFixed-v0`` (recipe ``hand_hold``), changed
so that it matches the Route A task:

* forearm held palm down (pro_sup = +90 deg; the MyoSuite task is palm up, where gravity
  extends the wrist), wrist deviation held at 0 and the fingers held in a fixed grip. These
  joints are held by equality constraints, so wrist flexion is the only free joint;
* the loose ball and the goal marker are removed; a cup (cylinder, default 0.3 kg, radius 4 cm,
  height 10 cm) is fixed rigidly to the hand, 8 cm distal and 4 cm palmar of the wrist axis,
  as in the Route A models. It has no contacts, so it cannot be dropped. Contacts are switched
  off in the whole model (all other joints are held, so nothing can collide in a useful way);
* only the six wrist muscles (ECRL, ECRB, ECU, FCR, FCU, PL) are kept, as in Route A. The
  extensors (ECRL, ECRB, ECU) are scaled to ``extensor_strength`` of their maximum force
  (active and passive force both scale, as with max isometric force in OpenSim);
* an ideal torque motor acts on wrist flexion. + = flexing torque, so the motor must give a
  negative (extending) torque to hold the cup up.

Motor-only mode (``action="motor"``): every muscle gets the same fixed excitation
(``muscle_excitation``, default 0.01, the Moco lower bound) and the policy sets only the motor
torque. Mode ``"muscles+motor"`` adds the six wrist-muscle excitations to the action
(mapped from [-1, 1] as in MyoSuite, 1 / (1 + exp(-5 (a - 0.5)))) and the six muscle
activations to the observation; the reward then also penalises mean squared excitation.
``reference`` may name a Moco solution (.sto) to track instead of the minimum-jerk curve.

Task (same as Route A): start at +30 deg (dropped), minimum-jerk move to -15 deg (extended) in
0.7 s, then hold until 1.0 s. Control period 0.01 s (5 physics steps of 2 ms), 100 steps.

Reward per step: exp(-(e/5 deg)^2) - w_tau * tau^2 - w_dtau * (delta tau)^2, with e the error
to the reference angle and tau the motor torque in Nm.
"""
from __future__ import annotations

import math

import gymnasium as gym
import mujoco
import numpy as np

WRIST_MUSCLES = ["ECRL", "ECRB", "ECU", "FCR", "FCU", "PL"]
EXTENSORS = ["ECRL", "ECRB", "ECU"]
HELD_POSE_RAD = {                      # joints held by equality constraints (rad)
    "pro_sup": math.pi / 2,            # palm down
    "deviation": 0.0,
    "cmc_abduction": 0.3, "cmc_flexion": 0.3, "mp_flexion": 0.3, "ip_flexion": 0.3,
    **{f"mcp{i}_flexion": 0.9 for i in range(2, 6)},
    **{f"mcp{i}_abduction": 0.0 for i in range(2, 6)},
    **{f"pm{i}_flexion": 1.0 for i in range(2, 6)},
    **{f"md{i}_flexion": 0.6 for i in range(2, 6)},
}
CUP_RADIUS, CUP_HEIGHT = 0.04, 0.10
CUP_DISTAL, CUP_PALMAR = 0.08, 0.04   # from the wrist axis (m), as in the Route A configs


def min_jerk_reference(t, start_deg=30.0, end_deg=-15.0, move_s=0.7):
    """Reference wrist angle (rad) and speed (rad/s): minimum-jerk move, then hold."""
    s = np.clip(np.asarray(t, dtype=float) / move_s, 0.0, 1.0)
    a, b = math.radians(start_deg), math.radians(end_deg)
    q = a + (b - a) * (10 * s**3 - 15 * s**4 + 6 * s**5)
    qd = (b - a) * (30 * s**2 - 60 * s**3 + 30 * s**4) / move_s
    qd = np.where(np.asarray(t) >= move_s, 0.0, qd)
    return q, qd


def load_moco_reference(path, coord="/jointset/radiocarpal/flexion/value"):
    """Wrist angle (rad) and speed (rad/s) vs time from a Moco solution (.sto). In MoBL-ARMS the
    'flexion' coordinate is the total wrist angle (radiocarpal 0.5 x flexion plus the coupled
    midcarpal wrist_hand_r3 = 0.5 x flexion), so it compares directly with MyoHand 'flexion'."""
    import pandas as pd
    with open(path) as f:
        n = next(i for i, line in enumerate(f) if line.strip() == "endheader")
    tab = pd.read_csv(path, sep="\t", skiprows=n + 1)
    speed = coord.replace("/value", "/speed")
    return tab["time"].to_numpy(), tab[coord].to_numpy(), tab[speed].to_numpy()


def build_model(extensor_strength=0.08, cup_mass=0.3, motor_limit=1.0, muscle_ctrl=False):
    """Compile the modified MyoHand model. Returns (MjModel, info dict)."""
    from myosuite.core.model_builder import build_from_recipe

    _, spec0 = build_from_recipe("hand_hold")
    spec = spec0.copy()
    # remove the loose object and the goal marker of the MyoSuite task
    spec.delete(spec.body("object"))
    spec.delete(spec.site("goal"))
    # keep only the six wrist muscles (and their tendons)
    for act in list(spec.actuators):
        if act.name not in WRIST_MUSCLES:
            tendon = act.target
            spec.delete(act)
            try:
                spec.delete(spec.tendon(tendon))
            except Exception:
                pass
    for name in EXTENSORS:
        act = spec.actuator(name)
        act.gainprm[2] *= extensor_strength
        act.biasprm[2] *= extensor_strength
    # hold every joint except wrist flexion
    for jname, val in HELD_POSE_RAD.items():
        eq = spec.add_equality()
        eq.name = f"hold_{jname}"
        eq.type = mujoco.mjtEq.mjEQ_JOINT
        eq.name1 = jname
        eq.data[0] = val
        eq.solref = [0.005, 1.0]
    # ideal wrist motor
    mot = spec.add_actuator()
    mot.name = "wrist_motor"
    mot.trntype = mujoco.mjtTrn.mjTRN_JOINT
    mot.target = "flexion"
    mot.gainprm[0] = 1.0
    mot.ctrllimited = mujoco.mjtLimited.mjLIMITED_TRUE
    mot.ctrlrange = [-motor_limit, motor_limit]

    # place the cup: find wrist axis position, distal and palmar directions with the held pose
    m = spec.compile()
    d = mujoco.MjData(m)
    for jname, val in HELD_POSE_RAD.items():
        d.qpos[m.jnt_qposadr[m.joint(jname).id]] = val
    mujoco.mj_kinematics(m, d)
    jid = m.joint("flexion").id
    wrist = d.xanchor[jid].copy()
    hand_bid = m.body("capitate").id
    tip0 = d.xpos[m.body("proxph3").id].copy()
    distal = tip0 - wrist
    distal /= np.linalg.norm(distal)
    qadr = m.jnt_qposadr[jid]
    d.qpos[qadr] += 0.01                     # + flexion moves the fingers palmar-wards
    mujoco.mj_kinematics(m, d)
    palmar = d.xpos[m.body("proxph3").id] - tip0
    palmar -= palmar.dot(distal) * distal
    palmar /= np.linalg.norm(palmar)
    d.qpos[qadr] -= 0.01
    mujoco.mj_kinematics(m, d)
    cup_world = wrist + CUP_DISTAL * distal + CUP_PALMAR * palmar
    R = d.xmat[hand_bid].reshape(3, 3)
    pos_local = R.T @ (cup_world - d.xpos[hand_bid])
    # cup axis vertical in the world at flexion 0
    z_local = R.T @ np.array([0.0, 0.0, 1.0])
    quat = np.zeros(4)
    mujoco.mju_quatZ2Vec(quat, z_local)

    cup = spec.body("capitate").add_body()
    cup.name = "cup"
    cup.pos = pos_local
    cup.quat = quat
    g = cup.add_geom()
    g.name = "cup"
    g.type = mujoco.mjtGeom.mjGEOM_CYLINDER
    g.size = [CUP_RADIUS, CUP_HEIGHT / 2, 0]
    g.mass = cup_mass
    g.contype = 0
    g.conaffinity = 0
    g.rgba = [0.85, 0.85, 0.9, 1.0]
    s = cup.add_site()
    s.name = "cup_site"
    # every joint but wrist flexion is held and the cup has no contacts: switch contacts off
    spec.option.disableflags |= mujoco.mjtDisableBit.mjDSBL_CONTACT
    model = spec.compile()
    info = {"wrist_axis_world": wrist, "distal": distal, "palmar": palmar}
    return model, info


class WristMotorEnv(gym.Env):
    """See the module docstring."""

    metadata = {"render_modes": ["rgb_array"], "render_fps": 100}

    def __init__(self, extensor_strength=0.08, cup_mass=0.3, motor_limit=1.0,
                 muscle_excitation=0.01, action="motor", substeps=5, duration=1.0, move_s=0.7,
                 start_deg=30.0, end_deg=-15.0, start_jitter_deg=2.0, w_tau=0.05, w_dtau=0.5, effort="default", w_effort=0.5,
                 push=None, reference="min-jerk", render_mode=None, seed=None):
        self.model, self.info = build_model(extensor_strength, 0.3, motor_limit)
        self.data = mujoco.MjData(self.model)
        m = self.model
        self.cup_bid = m.body("cup").id
        self._cup_mass0 = float(m.body_mass[self.cup_bid])
        self._cup_inertia0 = m.body_inertia[self.cup_bid].copy()
        self.set_cup_mass(cup_mass)
        self.jid = m.joint("flexion").id
        self.qadr, self.dadr = m.jnt_qposadr[self.jid], m.jnt_dofadr[self.jid]
        self.motor = m.actuator("wrist_motor").id
        self.muscles = [m.actuator(n).id for n in WRIST_MUSCLES]
        self.motor_limit = motor_limit
        self.excitation = muscle_excitation
        self.mode = action
        self.substeps = substeps
        self.dt = m.opt.timestep * substeps
        self.n_steps = int(round(duration / self.dt))
        self.move_s, self.start_deg, self.end_deg = move_s, start_deg, end_deg
        self.start_jitter = start_jitter_deg
        self.w_tau, self.w_dtau = w_tau, w_dtau
        # effort="moco": penalty w_effort * (sum of squared muscle excitations + (tau / limit)^2),
        # the same weighting as Moco's MocoControlGoal in the K2 study (motor weighted like one
        # muscle, its control being torque / limit); replaces the torque and excitation terms
        self.effort, self.w_effort = effort, w_effort
        self.push = push          # dict(force_N, t0, dur) or None: downward force on the cup
        # reference: "min-jerk" (move then hold) or a Moco solution .sto (e.g. the MoBL-ARMS
        # baseline results/baseline_solution.sto); the start and end angles then come from it
        self.reference = reference
        self._moco = None
        if reference != "min-jerk":
            self._moco = load_moco_reference(reference)
            self.start_deg = math.degrees(self._moco[1][0])
            self.end_deg = math.degrees(self._moco[1][-1])
        self.render_mode = render_mode
        self._renderer = None
        n_act = 1 if action == "motor" else 1 + len(self.muscles)
        self.action_space = gym.spaces.Box(-1.0, 1.0, (n_act,), np.float32)
        n_obs = 8 if action == "motor" else 8 + len(self.muscles)   # + muscle activations
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, (n_obs,), np.float32)
        self._rng = np.random.default_rng(seed)
        # held pose as the initial qpos
        self._qpos0 = self.data.qpos.copy()
        for jname, val in HELD_POSE_RAD.items():
            self._qpos0[m.jnt_qposadr[m.joint(jname).id]] = val

    # -- helpers --------------------------------------------------------------------------
    def set_cup_mass(self, mass):
        k = mass / self._cup_mass0
        self.model.body_mass[self.cup_bid] = mass
        self.model.body_inertia[self.cup_bid] = self._cup_inertia0 * k
        self.cup_mass = mass

    def gravity_torque(self, flexion_deg):
        """Gravity torque on wrist flexion (Nm, + = flexing) at zero speed."""
        d = mujoco.MjData(self.model)
        d.qpos[:] = self._qpos0
        d.qpos[self.qadr] = math.radians(flexion_deg)
        mujoco.mj_forward(self.model, d)
        return float(-d.qfrc_bias[self.dadr])

    def _ref(self, t):
        if self._moco is not None:
            tt, q, qd = self._moco
            return float(np.interp(t, tt, q)), float(np.interp(t, tt, qd))
        q, qd = min_jerk_reference(t, self.start_deg, self.end_deg, self.move_s)
        return float(q), float(qd)

    def _obs(self):
        t = self.data.time
        q, qd = self.data.qpos[self.qadr], self.data.qvel[self.dadr]
        qr, qdr = self._ref(t)
        qr_next, _ = self._ref(t + 0.05)
        obs = [q - qr, qd - qdr, q, qd / 10.0, qr, qr_next - qr, t / (self.n_steps * self.dt),
               self._last_tau / self.motor_limit]
        if self.mode != "motor":
            obs += list(self.data.act[self.model.actuator_actadr[self.muscles]])
        return np.array(obs, dtype=np.float32)

    # -- gym API --------------------------------------------------------------------------
    def reset(self, *, seed=None, options=None):
        if seed is not None:
            self._rng = np.random.default_rng(seed)
        mujoco.mj_resetData(self.model, self.data)
        self.data.qpos[:] = self._qpos0
        q0 = math.radians(self.start_deg + self._rng.uniform(-self.start_jitter, self.start_jitter))
        self.data.qpos[self.qadr] = q0
        self.data.ctrl[self.muscles] = self.excitation
        self.data.act[:] = self.excitation          # muscles start at steady state
        mujoco.mj_forward(self.model, self.data)
        self._k = 0
        self._last_tau = 0.0
        self._push_on = False
        return self._obs(), {}

    def step(self, action):
        a = np.clip(np.asarray(action, dtype=float), -1.0, 1.0)
        tau = float(a[0]) * self.motor_limit
        self.data.ctrl[self.motor] = tau
        if self.mode == "motor":
            self.data.ctrl[self.muscles] = self.excitation
        else:
            # MyoSuite's action normalisation: a = 0 gives excitation 0.076, a = 1 gives 0.92
            self.data.ctrl[self.muscles] = 1.0 / (1.0 + np.exp(-5.0 * (a[1:] - 0.5)))
        for _ in range(self.substeps):
            if self.push is not None:
                t = self.data.time
                on = self.push["t0"] <= t < self.push["t0"] + self.push["dur"]
                self.data.xfrc_applied[self.cup_bid, 2] = -self.push["force_N"] if on else 0.0
            mujoco.mj_step(self.model, self.data)
        self._k += 1
        qr, _ = self._ref(self.data.time)
        e_deg = math.degrees(self.data.qpos[self.qadr] - qr)
        dtau = tau - self._last_tau
        reward = math.exp(-(e_deg / 5.0) ** 2) - self.w_dtau * dtau**2
        if self.effort == "moco":
            u2 = (tau / self.motor_limit) ** 2
            if self.mode != "motor":
                u2 += float(np.sum(self.data.ctrl[self.muscles] ** 2))
            reward -= self.w_effort * u2
        else:
            reward -= self.w_tau * tau**2
            if self.mode != "motor":
                reward -= 0.1 * float(np.mean(self.data.ctrl[self.muscles] ** 2))
        self._last_tau = tau
        truncated = self._k >= self.n_steps
        info = {"t": self.data.time, "q_deg": math.degrees(self.data.qpos[self.qadr]),
                "ref_deg": math.degrees(qr), "tau": tau, "err_deg": e_deg,
                "exc2": float(np.sum(self.data.ctrl[self.muscles] ** 2)),
                "act": self.data.act[self.model.actuator_actadr[self.muscles]].copy()}
        return self._obs(), reward, False, truncated, info

    def render(self):
        if self._renderer is None:
            self._renderer = mujoco.Renderer(self.model, 480, 640)
        self._renderer.update_scene(self.data, camera="hand_side_exter")
        return self._renderer.render()

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None
