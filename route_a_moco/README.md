# route_a_moco: optimal control with OpenSim Moco (Route A)

Route A predicts the cup lift-and-hold with OpenSim Moco: the solver finds the muscle
excitations that move the wrist from +30 degrees (dropped) to -15 degrees (extended) in 1 s and
hold it there, with the least muscle effort. Run every script with the `wrist-opensim`
environment from the repository root. The model is chosen by `$WRIST_CONFIG`
(default `config/baseline.yaml` = MoBL-ARMS; `config/planar.yaml` = planar model), and
`$WRIST_RESULTS_DIR` changes the output folder (default `results/`).

| Script | What it does | Reads | Writes |
|---|---|---|---|
| `common.py` | Shared helpers: config loading and repository paths. | config | - |
| `inspect_model.py` | Lists every coordinate, muscle and body of an OpenSim model, so that names used later are read from the model. | `models/MOBL_ARMS_fixed_41.osim` | `results/model_inventory.md` |
| `build_planar_model.py` | Builds the planar two-muscle wrist model in code (forearm fixed palm down, hand on one pin joint, one lumped extensor and one lumped flexor). | `config/planar.yaml` | `models/planar_wrist.osim` |
| `build_model.py` | Builds the task model: sets the posture (elbow 90 degrees, palm down), welds all joints except the wrist, keeps the six wrist muscles (ECRL, ECRB, ECU, FCR, FCU, PL), adds the 0.3 kg cup and a reserve actuator, and prints the gravity torque at the wrist. `--strength` scales the extensors. | model in `models/`, config | `results/baseline_processed.osim` (not in git) |
| `solve_baseline.py` | Solves the lift-and-hold problem (effort plus tracking of a minimum-jerk move and hold), coarse mesh first, then refined. `--torque-driven` replaces the muscles by an ideal actuator. | config | `results/<tag>_solution.sto`, `_report.json`, `_gravity_torque.csv`, `_processed.osim` |
| `plot_results.py` | Report figures of one solution: wrist angle, activations, reserve torque against gravity torque, mean activation per muscle. | `results/<tag>_solution.sto` and report | `results/<tag>_*.png` |
| `sweep_weakness.py` | K1: scales extensor strength down and re-solves at each level, then bisects between the weakest passing and the strongest failing level. Rows are appended as they finish, so a sweep can be split over processes and resumed. | config, earlier solutions with `--warm-start` | `results/<tag>_k1_sweep.csv`, `_k1_summary.json`, `_k1_solutions/` |
| `assist_study.py` | K2/K3: at failing strength levels, bisects the smallest motor torque limit and the smallest spring stiffness (rest angle -60 degrees) that restore the task; at passing levels, compares muscle effort with and without the spring. | config, `--guess` solution | `results/<tag>_assist_runs.csv`, `_assist_summary.json`, `_assist_solutions/` |

Pass rules (K1, also used by K2): the solver converges, the reserve torque stays at or below 10 %
of the peak gravity torque at the wrist, and the wrist stays within 2 degrees of the target during
the hold (the last 0.3 s). The reserve actuator is an ideal torque generator on the wrist that is
heavily penalised in the cost; when it has to do real work, the muscles cannot do the task alone.

The exact commands used for the MoBL-ARMS and planar results are in the main `README.md`; the
numbers are in `results/SUMMARY.md`.
