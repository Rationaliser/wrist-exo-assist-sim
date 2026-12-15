#!/bin/bash
# Live demonstration of the pipeline, about 3.5 minutes of computing in total.
# Each step waits for Enter, so it can be explained while it runs.
# New outputs go to a temporary folder; the saved results in results/ are not overwritten.
#
#   bash demo/live_demo.sh            # all steps
#   bash demo/live_demo.sh 3          # start at step 3
#
# MoBL-ARMS steps need models/MOBL_ARMS_fixed_41.osim (SimTK licence, not in the repo).

R="$(cd "$(dirname "$0")/.." && pwd)"
PO=${PO:-$HOME/miniforge3/envs/wrist-opensim/bin/python}
PM=${PM:-$HOME/miniforge3/envs/wrist-myosuite/bin/python}
OUT=${OUT:-/tmp/wrist_demo}
START=${1:-1}
mkdir -p "$OUT/run"
export WRIST_RESULTS_DIR="$OUT"
# A sourced ROS (or other) environment puts its own Python 3.10 packages and libraries on the
# search paths; the conda environments must not see them.
unset PYTHONPATH LD_LIBRARY_PATH
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
cd "$R" || exit 1

step() {  # number, title
  [ "$1" -lt "$START" ] && return 1
  echo; echo "=== Step $1: $2"; read -r -p "    [Enter to run] " _; return 0
}
show() { [ -n "$NOSHOW" ] && return; command -v xdg-open > /dev/null && xdg-open "$1" > /dev/null 2>&1 & }

if step 1 "Unit tests: model build, posture, muscles, gravity torque (MoBL-ARMS config)"; then
  $PO -m pytest -q
fi

if step 2 "MoBL-ARMS: build the task model and print the gravity torque at start and target"; then
  $PO route_a_moco/build_model.py 2>&1 | grep -E "free coordinates|kept 6|welded|gravity torque" | cut -c1-110
fi

if step 3 "Planar model: build it in code, then solve the lift-and-hold task with Moco (about 20 s)"; then
  export WRIST_CONFIG="$R/config/planar.yaml"
  $PO route_a_moco/build_planar_model.py | tail -3
  (cd "$OUT/run" && $PO "$R/route_a_moco/solve_baseline.py" --tag planar) 2>&1 \
    | grep -E "success=|EXIT|hold|reserve_.*peak"
  $PO route_a_moco/plot_results.py --tag planar > /dev/null && show "$OUT/planar_wrist_angle.png"
  unset WRIST_CONFIG
fi

if step 4 "K1 on the planar model: three strength levels, pass/fail rules (about 35 s)"; then
  (cd "$OUT/run" && WRIST_CONFIG="$R/config/planar.yaml" $PO "$R/route_a_moco/sweep_weakness.py" \
    --tag planar --factors 1.0,0.12,0.1 --bisect 0 --coarse-only) 2>&1 | grep "ok="
fi

if step 5 "K2 on the planar model: motor and spring at 8 % strength (about 25 s)"; then
  (cd "$OUT/run" && WRIST_CONFIG="$R/config/planar.yaml" $PO "$R/route_a_moco/assist_study.py" \
    --tag planar --weak 0.08 --steps 0 --motor-max 0.3 --spring-max 0.3 --coarse-only) 2>&1 | grep -- "->"
fi

if step 6 "MoBL-ARMS results computed beforehand: baseline video, K1 sweep, K2/K3"; then
  show results/baseline_simulation.mp4
  show results/baseline_k1_sweep.png
  show results/baseline_assist.png
  $PO - results/baseline_k1_sweep.csv <<'PY'
import csv, sys
rows = sorted(csv.DictReader(open(sys.argv[1])), key=lambda r: -float(r["strength_factor"]))
print(f"    {'strength':>9}  {'task':>4}  {'hold err':>10}  {'reserve':>13}  {'ext act':>7}  {'solve':>8}  solver status")
for r in rows:
    def num(k, fmt):
        try:
            return format(float(r[k]), fmt)
        except ValueError:
            return "-"
    ok = "ok" if r["task_ok"] == "True" else "FAIL"
    print(f"    {100 * float(r['strength_factor']):7.2f} %  {ok:>4}  {num('hold_max_error_deg', '6.2f')} deg"
          f"  {num('reserve_peak_pct_gravity', '6.2f')} % grav  {num('ext_activation_peak', '7.2f')}"
          f"  {float(r['solve_time_s']) / 60:4.1f} min  {r['status']}")
PY
fi

if step 7 "Route B: MyoSuite environment check (MuJoCo, 200 random steps)"; then
  MUJOCO_GL=egl $PM route_b_rl/smoke_test.py | tail -4
  git checkout -q -- results/myosuite_frames results/myosuite_smoke.md 2> /dev/null
fi

# Route B steps need a trained motor-only policy in results/tmp/p4/ppo (local, not in the repo).
if step 8 "Route B: MyoSuite hand palm down, 0.3 kg cup, extensors at 8 %, motor off (about 5 s)"; then
  MUJOCO_GL=egl $PM route_b_rl/demo_route_b.py drop --out "$OUT" 2>&1 | grep -v Warning
  show "$OUT/routeB_motor_off.mp4"
fi

if step 9 "Route B: trained RL policy (PPO) drives the wrist motor, 0.3 kg cup (about 10 s)"; then
  MUJOCO_GL=egl $PM route_b_rl/demo_route_b.py policy --out "$OUT" 2>&1 | grep -v Warning
  show "$OUT/routeB_ppo_cup030.mp4"
fi

if step 10 "Route B: 0.6 kg cup and a push in the hold: fixed plan vs RL policy vs PD (about 10 s)"; then
  MUJOCO_GL=egl $PM route_b_rl/demo_route_b.py robust --out "$OUT" 2>&1 | grep -v Warning
  show "$OUT/routeB_cup060_plan_vs_ppo.mp4"
fi

echo; echo "Demo outputs are in $OUT"
