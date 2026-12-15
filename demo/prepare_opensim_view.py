"""Prepare a folder for watching the MoBL-ARMS solutions in OpenSim Creator.

OpenSim Creator (https://github.com/ComputationalBiomechanicsLab/opensim-creator/releases) can open
an OpenSim model and play a motion file on it. This script writes, to results/tmp/opensim_view/
(not in git):

  task_model_display.osim   the processed MoBL-ARMS task model, raised by 0.5 m for display
  Geometry/                 link to models/Geometry (bone meshes)
  1_baseline_100pct.sto     baseline, full strength (refined mesh)
  2_k1_11.75pct_pass.sto    extensors at 11.75 %: the task still succeeds (coarse mesh)
  3_k1_11.50pct_fail.sto    extensors at 11.5 %: the task fails, hold drift 2.10 deg (coarse mesh)
  4_k2_8pct_motor0.28.sto   extensors at 8 % with a 0.28 Nm wrist motor (coarse mesh)

Why the display copy: OpenSim puts the ground origin at the top of the thorax, so the arm hangs
below OpenSim Creator's floor (y = 0). The display copy moves everything that is fixed to ground
(the sternoclavicular weld, the thorax mesh, the thorax wrap surface and marker C7) up by the same
0.5 m. This only moves the model in the picture: with uniform gravity the joint angles, muscle
lengths, moment arms, inverse dynamics and the wrist gravity torque are unchanged, and --check
verifies that against the original model. The simulation results in results/ are not touched.
Do not use the display copy for new solves.

The processed model results/baseline_processed.osim is built from MoBL-ARMS (models/, not in git)
by route_a_moco/build_model.py; this script runs it first if the file is missing.

Usage (wrist-opensim env, from the repository root):
    python demo/prepare_opensim_view.py            # write the folder
    python demo/prepare_opensim_view.py --check    # also compare display copy and original
Then open task_model_display.osim in OpenSim Creator and load one of the .sto files as a motion.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import opensim as osim

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "results"
PROCESSED = RESULTS / "baseline_processed.osim"
OUT = RESULTS / "tmp" / "opensim_view"
DISPLAY = OUT / "task_model_display.osim"
GEOM = REPO / "models" / "Geometry"
LIFT_M = 0.5
LIFT_FRAME = "ground_display_lift"
MOTIONS = {
    "1_baseline_100pct.sto": RESULTS / "baseline_solution.sto",
    "2_k1_11.75pct_pass.sto": RESULTS / "baseline_k1_solutions" / "f0.1175.sto",
    "3_k1_11.50pct_fail.sto": RESULTS / "baseline_k1_solutions" / "f0.1150.sto",
    "4_k2_8pct_motor0.28.sto": RESULTS / "baseline_assist_solutions" / "motor_f0.0800_v0.2812.sto",
}


if GEOM.exists():                       # lets OpenSim find the meshes when it loads the model
    osim.ModelVisualizer.addDirToGeometrySearchPaths(str(GEOM))


def ensure_processed_model():
    if PROCESSED.exists():
        return
    print(f"{PROCESSED.relative_to(REPO)} is missing; building it with route_a_moco/build_model.py")
    env = dict(os.environ, WRIST_CONFIG=str(REPO / "config" / "baseline.yaml"))
    subprocess.run([sys.executable, str(REPO / "route_a_moco" / "build_model.py")], cwd=REPO, env=env,
                   check=True)


def write_display_copy(dy=LIFT_M):
    """Raise everything fixed to ground by dy along +Y (gravity is along -Y)."""
    model = osim.Model(str(PROCESSED))
    ground = model.updGround()
    geoms = [ground.get_attached_geometry(k).clone() for k in range(ground.getPropertyByName("attached_geometry").size())]
    ground.updPropertyByName("attached_geometry").clear()
    lift = osim.PhysicalOffsetFrame(LIFT_FRAME, ground, osim.Transform(osim.Vec3(0, dy, 0)))
    model.addComponent(lift)
    for g in geoms:                                   # thorax mesh
        lift.attachGeometry(g)
    moved = [f"{len(geoms)} ground mesh(es)"]
    for j in range(model.getJointSet().getSize()):    # joints whose parent frame sits in ground
        joint = model.updJointSet().get(j)
        for k in range(joint.getPropertyByName("frames").size()):
            f = osim.PhysicalOffsetFrame.safeDownCast(joint.upd_frames(k))
            if f is not None and f.getSocket("parent").getConnecteePath() in ("/ground", "ground"):
                t = f.get_translation()
                f.set_translation(osim.Vec3(t.get(0), t.get(1) + dy, t.get(2)))
                moved.append(f"joint {joint.getName()}")
    ws = ground.upd_WrapObjectSet()                   # wrap surfaces fixed to ground
    for i in range(ws.getSize()):
        t = ws.get(i).get_translation()
        ws.get(i).set_translation(osim.Vec3(t.get(0), t.get(1) + dy, t.get(2)))
        moved.append(f"wrap {ws.get(i).getName()}")
    ms = model.updMarkerSet()                         # markers fixed to ground
    for i in range(ms.getSize()):
        mk = ms.get(i)
        if mk.getParentFrameName() in ("/ground", "ground"):
            t = mk.get_location()
            mk.set_location(osim.Vec3(t.get(0), t.get(1) + dy, t.get(2)))
            moved.append(f"marker {mk.getName()}")
    model.finalizeConnections()
    model.printToXML(str(DISPLAY))
    print(f"wrote {DISPLAY.relative_to(REPO)}: raised by {dy} m ({', '.join(moved)})")


def link_geometry():
    dst = OUT / "Geometry"
    if dst.is_symlink() or dst.exists():
        return
    if not GEOM.exists():
        print(f"warning: {GEOM.relative_to(REPO)} not found; bones will not be drawn")
        return
    try:
        dst.symlink_to(os.path.relpath(GEOM, OUT), target_is_directory=True)
    except OSError:                                   # no symlinks (e.g. some Windows set-ups)
        shutil.copytree(GEOM, dst)


def set_row(model, state, table, row):
    vals = table.getRowAtIndex(row)
    for j, lab in enumerate(table.getColumnLabels()):
        if lab.endswith("/value") or lab.endswith("/speed"):
            c = osim.Coordinate.safeDownCast(model.getComponent(lab.rsplit("/", 1)[0]))
            if lab.endswith("/value"):
                c.setValue(state, vals[j], False)
            else:
                c.setSpeedValue(state, vals[j])


def check():
    sys.path.insert(0, str(REPO / "route_a_moco"))
    from build_model import gravity_torques

    a, b = osim.Model(str(PROCESSED)), osim.Model(str(DISPLAY))
    sa, sb = a.initSystem(), b.initSystem()
    ca, cb = a.getCoordinateSet(), b.getCoordinateSet()
    names = [ca.get(i).getName() for i in range(ca.getSize())]
    table = osim.TimeSeriesTable(str(MOTIONS["1_baseline_100pct.sto"]))
    rows = [0, table.getNumRows() // 2, table.getNumRows() - 1]
    worst = dict(coord=0.0, idyn=0.0, grav=0.0, length=0.0, arm=0.0)
    for r in rows:
        set_row(a, sa, table, r)
        set_row(b, sb, table, r)
        a.realizeDynamics(sa)
        b.realizeDynamics(sb)
        qa = np.array([ca.get(n).getValue(sa) for n in names])
        qb = np.array([cb.get(n).getValue(sb) for n in names])
        worst["coord"] = max(worst["coord"], float(np.abs(qa - qb).max()))
        ia = osim.InverseDynamicsSolver(a).solve(sa, osim.Vector(sa.getNU(), 0.0))
        ib = osim.InverseDynamicsSolver(b).solve(sb, osim.Vector(sb.getNU(), 0.0))
        worst["idyn"] = max(worst["idyn"], max(abs(ia.get(i) - ib.get(i)) for i in range(ia.size())))
        q = ca.get("flexion").getValue(sa)
        ga, gb = gravity_torques(a, "flexion", [q])[0], gravity_torques(b, "flexion", [q])[0]
        worst["grav"] = max(worst["grav"], abs(ga - gb))
        for i in range(a.getMuscles().getSize()):
            ma, mb = a.getMuscles().get(i), b.getMuscles().get(i)
            worst["length"] = max(worst["length"], abs(ma.getLength(sa) - mb.getLength(sb)))
            worst["arm"] = max(worst["arm"], abs(ma.computeMomentArm(sa, ca.get("flexion"))
                                                 - mb.computeMomentArm(sb, cb.get("flexion"))))
        hand_a = a.getBodySet().get("hand").getPositionInGround(sa)
        hand_b = b.getBodySet().get("hand").getPositionInGround(sb)
        print(f"t = {table.getIndependentColumn()[r]:.2f} s, flexion {np.degrees(q):+7.2f} deg: gravity torque "
              f"{ga:.6f} Nm (original) vs {gb:.6f} Nm (display); hand raised by "
              f"{hand_b.get(1) - hand_a.get(1):.4f} m")
    print("largest difference, original vs display copy:")
    print(f"  joint angles {worst['coord']:.1e} rad, inverse dynamics {worst['idyn']:.1e} N or Nm, "
          f"wrist gravity torque {worst['grav']:.1e} Nm")
    print(f"  muscle lengths {worst['length']:.1e} m, flexion moment arms {worst['arm']:.1e} m")
    ok = worst["coord"] < 1e-12 and worst["idyn"] < 1e-9 and worst["grav"] < 1e-9 \
        and worst["length"] < 1e-12 and worst["arm"] < 1e-12
    print("check passed: the display copy only moves the picture" if ok else "CHECK FAILED")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare the display copy with the original")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    ensure_processed_model()
    write_display_copy()
    link_geometry()
    for name, src in MOTIONS.items():
        if src.exists():
            shutil.copyfile(src, OUT / name)
        else:
            print(f"warning: {src.relative_to(REPO)} not found, {name} skipped")
    print(f"motions: {', '.join(sorted(p.name for p in OUT.glob('*.sto')))}")
    ok = check() if args.check else True
    print("\nOpen it in OpenSim Creator, then load a motion (.sto) from the same folder:")
    print(f"  <OpenSim Creator folder>/bin/osc {DISPLAY.relative_to(REPO)}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
