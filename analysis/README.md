# analysis: figures and videos

Scripts that turn saved results into figures and videos. They do not run new simulations,
except the MyoSuite grid, which replays the controllers in MuJoCo.

| Script | Environment | Reads | Writes |
|---|---|---|---|
| `pipeline_diagram.py` | any with matplotlib | - | `results/pipeline_diagram.png` (method overview) |
| `comparison_concept.py` | any with matplotlib | - | `results/comparison_concept.png` (why optimal control and RL are compared) |
| `model_schematic.py` | any with matplotlib | - | `results/planar_model_schematic.png` |
| `render_mobl_model.py` | wrist-opensim | MoBL-ARMS model and meshes | `results/mobl_arms_model.png` (full model and wrist close-up) |
| `plot_k1.py` | any with matplotlib | `results/<tag>_k1_sweep.csv` | `results/<tag>_k1_sweep.png` (activation, reserve and hold drift against strength) |
| `plot_assist.py` | any with matplotlib | `results/<tag>_assist_summary.json` | `results/<tag>_assist.png` (K2 assist needed, K3 effort saved) |
| `render_baseline_video.py` | wrist-opensim | `results/baseline_solution.sto`, `results/baseline_processed.osim`, `models/Geometry` | `results/baseline_simulation.mp4` |
| `render_solution_video.py` | wrist-opensim | any MoBL-ARMS solution `.sto` (`--sto`) | a video like the baseline one, with its own title, provenance line and activation scale (`results/videos/mobl_*.mp4`) |
| `render_myosuite_grid.py` | wrist-myosuite | trained policies (`results/route_b/policies/` or `results/tmp/p4/`) | 2x2 video of fixed plan, PD and the two PPO policies (`results/videos/myosuite_*_grid.mp4`) |

Pass `--stamp` to `plot_k1.py` and `plot_assist.py` to print which model and mesh produced the
figure. The commands used for the committed videos are in the docstrings of the two render
scripts and in `results/README.md`.
