"""K2/K3: wrist assistance, ideal motor vs passive torsional spring.

K2  At extensor strength levels where the unassisted task fails, find by bisection
    * the smallest torque limit (Nm) of an ideal wrist motor that restores the task, and
    * the smallest stiffness (Nm/rad) of a linear torsional spring at the wrist (rest angle
      SPRING_REST_DEG, i.e. it always pulls toward extension) that restores the task.
    "Restores" uses the same pass criteria as the K1 sweep (solver converged, reserve <= 10 %
    of gravity torque, hold error <= 2 deg).
K3  At strength levels where the task still passes unassisted, compare muscle effort
    (integral of summed squared excitations) with and without the spring.

Every solve is appended to results/<tag>_assist_runs.csv as soon as it finishes and successful
solutions go to results/<tag>_assist_solutions/, so the MoBL-ARMS study can be split over several
processes (one per strength level and device, each in its own working directory because of Moco's
stop file). The summary JSON is rebuilt from all rows in the CSV.

Usage (wrist-opensim env):
    python route_a_moco/assist_study.py --weak 0.08 --devices motor [--tag baseline]
        [--coarse-only] [--max-iter 600] [--guess results/baseline_k1_solutions/f0.2000.sto]
    python route_a_moco/assist_study.py --pass-levels 1.0 0.3 [--k3-stiffness K] [--k3-guess-own]
    python route_a_moco/assist_study.py --summarize
"""
import argparse
import csv
import json
import logging
import math
import sys
from pathlib import Path

import numpy as np
import opensim as osim
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RESULTS_DIR, load_config  # noqa: E402
from sweep_weakness import append_row, solve_at  # noqa: E402

log = logging.getLogger("assist_study")

MOTOR = "assist_motor"
SPRING = "assist_spring"
MOTOR_WEIGHT = 1.0        # effort weight on the motor control (same as one muscle excitation)
SPRING_REST_DEG = -60.0   # end of the wrist range in extension: spring always extends the wrist


def add_motor(coord, limit_nm):
    def modify(model):
        ca = osim.CoordinateActuator(coord)
        ca.setName(MOTOR)
        ca.setOptimalForce(limit_nm)
        ca.setMinControl(-1.0)
        ca.setMaxControl(1.0)
        model.addForce(ca)
    return modify


def add_spring(coord, stiffness, rest_deg=SPRING_REST_DEG):
    def modify(model):
        sp = osim.SpringGeneralizedForce(coord)
        sp.setName(SPRING)
        sp.setStiffness(stiffness)
        sp.setRestLength(math.radians(rest_deg))
        sp.setViscosity(0.0)
        model.addForce(sp)
    return modify


def spring_torque(stiffness, q_rad, rest_deg=SPRING_REST_DEG):
    """Generalized force of SpringGeneralizedForce: -k (q - rest); + = flexing."""
    return -stiffness * (q_rad - math.radians(rest_deg))


def motor_guess(src, dst):
    """Copy a saved solution and add a zero control column for the assist motor."""
    traj = osim.MocoTrajectory(str(src))
    t = traj.getTimeMat()
    tab = osim.TimeSeriesTable()
    tab.setColumnLabels([f"/forceset/{MOTOR}"])
    for ti in t:
        tab.appendRow(float(ti), osim.RowVector([0.0]))
    traj.insertControlsTrajectory(tab, False)
    traj.write(str(dst))
    return dst


def solution_path(tag, kind, factor, value):
    return RESULTS_DIR / f"{tag}_assist_solutions" / f"{kind or 'none'}_f{factor:.4f}_v{value:.4f}.sto"


def run_case(cfg, factor, kind, value, guess=None, tag=None, study=""):
    coord = cfg["names"]["wrist_flexion"]
    if kind == "motor":
        row, sol, _ = solve_at(cfg, factor, add_motor(coord, value), {f"/forceset/{MOTOR}": MOTOR_WEIGHT},
                               return_solution=True, guess_file=guess)
        row["assist_peak_Nm"] = float(np.max(np.abs(sol.getControlMat(f"/forceset/{MOTOR}"))) * value)
    elif kind == "spring":
        row, sol, model = solve_at(cfg, factor, add_spring(coord, value), return_solution=True,
                                   guess_file=guess)
        q = sol.getStateMat(model.getCoordinateSet().get(coord).getAbsolutePathString() + "/value")
        row["assist_peak_Nm"] = float(np.max(np.abs(spring_torque(value, q))))
    else:
        row, sol, _ = solve_at(cfg, factor, return_solution=True, guess_file=guess)
        row["assist_peak_Nm"] = 0.0
    row.update({"assist": kind or "none", "assist_value": value, "study": study})
    if tag is not None:
        if row["solver_success"]:
            out = solution_path(tag, kind, factor, value)
            out.parent.mkdir(parents=True, exist_ok=True)
            sol.write(str(out))
        append_row(RESULTS_DIR / f"{tag}_assist_runs.csv", row)
    log.info("  %s=%.4f at f=%.3f -> ok=%s, assist peak %.3f Nm, effort %.4g",
             kind or "none", value, factor, row["task_ok"], row["assist_peak_Nm"], row["muscle_effort"])
    return row


def bisect(run, hi, steps):
    """Smallest assist value in (0, hi] that passes; assumes pass/fail is monotonic in value."""
    rows = [run(hi)]
    if not rows[0]["task_ok"]:
        return None, rows
    lo = 0.0
    for _ in range(steps):
        mid = round(0.5 * (lo + hi), 6)
        r = run(mid)
        rows.append(r)
        lo, hi = (lo, mid) if r["task_ok"] else (mid, hi)
    return hi, rows


def summarize(tag, k1_csv):
    """Build <tag>_assist_summary.json from all rows in <tag>_assist_runs.csv."""
    runs = pd.read_csv(RESULTS_DIR / f"{tag}_assist_runs.csv")
    k1 = pd.read_csv(k1_csv) if k1_csv.exists() else None

    def unassisted(f):
        r = runs[(runs.assist == "none") & np.isclose(runs.strength_factor, f)]
        src = "assist study"
        if r.empty and k1 is not None:
            r = k1[np.isclose(k1.strength_factor, f)]
            src = "K1 sweep"
        return (None, None, None) if r.empty else (bool(r.task_ok.iloc[-1]),
                                                   float(r.muscle_effort.iloc[-1]), src)

    k2 = []
    k2_runs = runs[runs.study == "K2"]
    for f in sorted(k2_runs.strength_factor.unique(), reverse=True):
        entry = {"strength_factor": float(f)}
        ok0, _, src = unassisted(f)
        entry["unassisted_ok"], entry["unassisted_source"] = ok0, src
        for kind in ("motor", "spring"):
            r = k2_runs[np.isclose(k2_runs.strength_factor, f) & (k2_runs.assist == kind)]
            good = r[r.task_ok]
            # a value that failed once but passed when re-solved from another start counts as a pass
            bad = r[~r.task_ok & ~r.assist_value.isin(good.assist_value)]
            best = good.loc[good.assist_value.idxmin()] if not good.empty else None
            monotonic = good.empty or bad.empty or bad.assist_value.max() < good.assist_value.min()
            key = "motor_limit_min_Nm" if kind == "motor" else "spring_stiffness_min_Nm_per_rad"
            entry[key] = float(best.assist_value) if best is not None else None
            entry[f"{kind}_peak_" + ("used_Nm" if kind == "motor" else "torque_Nm")] = (
                float(best.assist_peak_Nm) if best is not None else None)
            entry[f"{kind}_largest_failing"] = float(bad.assist_value.max()) if not bad.empty else None
            entry[f"{kind}_runs"] = int(len(r))
            entry[f"{kind}_monotonic"] = bool(monotonic)
        entry["spring_enough"] = entry["spring_stiffness_min_Nm_per_rad"] is not None
        k2.append(entry)

    k3 = []
    for _, r1 in runs[(runs.study == "K3") & (runs.assist == "spring")].iterrows():
        ok0, e0, src = unassisted(r1.strength_factor)
        if e0 is None:
            continue
        k3.append({"strength_factor": float(r1.strength_factor),
                   "spring_stiffness_Nm_per_rad": float(r1.assist_value),
                   "effort_unassisted": e0, "unassisted_source": src,
                   "effort_with_spring": float(r1.muscle_effort),
                   "effort_reduction_pct": 100.0 * (1 - r1.muscle_effort / e0),
                   "both_ok": bool(ok0 and r1.task_ok)})
    k3.sort(key=lambda e: -e["strength_factor"])
    summary = {"motor_effort_weight": MOTOR_WEIGHT, "spring_rest_deg": SPRING_REST_DEG,
               "mesh_intervals": sorted(int(m) for m in runs.mesh_intervals.unique()),
               "k2": k2, "k3": k3}
    (RESULTS_DIR / f"{tag}_assist_summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=None)
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--weak", type=float, nargs="*", default=[], help="failing strength factors (K2)")
    ap.add_argument("--devices", nargs="*", default=["motor", "spring"], choices=["motor", "spring"])
    ap.add_argument("--unassisted", action="store_true",
                    help="also re-solve each weak level without assist (else the K1 sweep row is used)")
    ap.add_argument("--pass-levels", type=float, nargs="*", default=[], help="passing factors (K3)")
    ap.add_argument("--k3-stiffness", type=float, default=None,
                    help="spring stiffness for K3 (default: largest K2 minimum in the summary)")
    ap.add_argument("--motor-max", type=float, default=1.0, help="upper bracket, Nm")
    ap.add_argument("--spring-max", type=float, default=2.0, help="upper bracket, Nm/rad")
    ap.add_argument("--steps", type=int, default=6)
    ap.add_argument("--guess", default=None, help="saved solution (.sto) to warm-start every solve from")
    ap.add_argument("--k3-guess-own", action="store_true",
                    help="K3: warm-start from the K1 solution at the same strength factor")
    ap.add_argument("--coarse-only", action="store_true", help="no mesh refinement")
    ap.add_argument("--max-iter", type=int, default=None, help="override solver.max_iterations")
    ap.add_argument("--summarize", action="store_true", help="only rebuild the summary JSON")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    cfg = load_config(args.config)
    if args.coarse_only:
        cfg["solver"]["refine_mesh_intervals"] = None
    if args.max_iter:
        cfg["solver"]["max_iterations"] = args.max_iter
    k1_csv = RESULTS_DIR / f"{args.tag}_k1_sweep.csv"

    # sanity check of the spring sign: it must extend (negative torque) inside the wrist range
    assert spring_torque(1.0, math.radians(cfg["task"]["end_deg"])) < 0

    guess = Path(args.guess).resolve() if args.guess else None
    mguess = motor_guess(guess, Path.cwd() / "motor_guess.sto") if guess and "motor" in args.devices else None

    for f in args.weak:
        log.info("K2 at strength factor %.3f", f)
        if args.unassisted:
            run_case(cfg, f, None, 0.0, guess, args.tag, "K2")
        for kind in args.devices:
            g = mguess if kind == "motor" else guess
            hi = args.motor_max if kind == "motor" else args.spring_max
            vmin, _ = bisect(lambda v: run_case(cfg, f, kind, v, g, args.tag, "K2"), hi, args.steps)
            log.info("K2 f=%.3f %s minimum = %s", f, kind, vmin)

    if args.pass_levels:
        k = args.k3_stiffness
        if k is None:
            ks = [e["spring_stiffness_min_Nm_per_rad"] for e in summarize(args.tag, k1_csv)["k2"]
                  if e["spring_stiffness_min_Nm_per_rad"] is not None]
            k = max(ks) if ks else None
        if k is None:
            log.error("K3: no spring stiffness available")
        for f in args.pass_levels if k is not None else []:
            g = guess
            if args.k3_guess_own:
                own = RESULTS_DIR / f"{args.tag}_k1_solutions" / f"f{f:.4f}.sto"
                g = own if own.exists() else guess
            log.info("K3 at strength factor %.3f with spring k=%.4f", f, k)
            run_case(cfg, f, "spring", k, g, args.tag, "K3")

    if (RESULTS_DIR / f"{args.tag}_assist_runs.csv").exists():
        log.info(json.dumps(summarize(args.tag, k1_csv), indent=2))


if __name__ == "__main__":
    main()
