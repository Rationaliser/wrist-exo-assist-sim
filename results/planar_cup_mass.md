# Cup-mass sensitivity on the planar model (Route A, December 2026)

Model: planar two-muscle wrist model (`config/planar.yaml`), OpenSim 4.6 with Moco. Same task and
pass rules as K1: the solver converges, the reserve stays at or below 10 % of the peak gravity
torque, and the wrist stays within 2 degrees of the target during the hold. Spring rest angle
-60 degrees, motor effort weight 1.

Settings for all three cup masses: coarse mesh (30 intervals) refined to 60 intervals, cold starts
(no warm start), 2000-iteration cap. K1 bisection to 0.03-0.05 percentage points; K2 bisection
resolution 1/64 Nm (motor) and 1/32 Nm/rad (spring). The 0.3 kg column is a re-run with exactly
these settings; it replaces the P3 planar numbers in `SUMMARY.md` for this comparison (they agree
within the bisection steps: K1 10.62-10.75 %, motor 0.27 / 0.56 Nm, spring 0.28 / 0.69 Nm/rad).

| | cup 0.30 kg | cup 0.45 kg (+50 %) | cup 0.60 kg (+100 %) |
|---|---|---|---|
| Peak gravity torque at the wrist | 0.50 Nm | 0.63 Nm | 0.75 Nm |
| K1: the task fails below | 10.66-10.69 % | 11.87-11.90 % | 13.08-13.13 % |
| K2 motor limit, 8 % strength | 0.266 Nm | 0.375 Nm | 0.50 Nm |
| K2 spring, 8 % strength | 0.28 Nm/rad (peak 0.44 Nm) | 0.41 Nm/rad (peak 0.64 Nm) | 0.53 Nm/rad (peak 0.84 Nm) |
| K2 motor limit, 5 % strength | 0.56 Nm | 0.67 Nm | 0.78 Nm |
| K2 spring, 5 % strength | 0.69 Nm/rad (peak 1.08 Nm) | 0.84 Nm/rad (peak 1.33 Nm) | 1.03 Nm/rad (peak 1.62 Nm) |
| Spring peak torque / motor limit | 1.7-1.9 | 1.7-2.0 | 1.7-2.1 |

Reading the table: doubling the cup mass moves the weakness threshold from about 10.7 % to about
13.1 % of unimpaired extensor strength, and at 8 % strength the motor must be about 90 % stronger
(0.266 to 0.50 Nm). A spring is still enough in every case, but always needs a higher peak torque
than the motor. All K2 bisections were monotonic. Unassisted solves at 8 % and 5 % fail the task
for every cup mass.

Solver failures (all at levels that fail the task anyway):

- 0.6 kg cup, 6 % strength, coarse mesh: Maximum_Iterations_Exceeded (reserve 130 % of gravity).
- 0.3 kg cup, 5 % strength without assistance, coarse mesh: Maximum_Iterations_Exceeded
  (reserve 162 % of gravity).
- 0.45 kg cup, 6 % strength: the refinement to 60 intervals hit the iteration limit; the
  converged coarse-mesh solution is recorded instead and fails the task (reserve 132 % of gravity).

These are planar-model numbers. The Route B robustness tests use a different model (MyoSuite), so
absolute torques are not comparable (see `SUMMARY.md`, Route B).
