# DualAgent Experiment Workbench v2.2.3

A unified Windows-friendly desktop workbench for dual-agent experiment analysis and trajectory replay. It combines experiment statistics, initial-heading classification, map/algorithm comparisons, GOD baseline matching, OGR, data-quality checks, CSV/Excel export, experiment-folder/ZIP import, and global/A/B trajectory replay.

Windows launcher hotfix in v2.2.2: setup/build scripts call the virtual-environment Python directly (no `activate.bat` dependency), auto-repair missing environments, and keep startup errors visible. A source-launcher desktop shortcut can be created before building the EXE.

Highlights in v2.2.1:

- Cleaner experiment detail table with success/failure color coding and sortable columns.
- Replay timeline and play/speed controls in a reserved, always-visible bottom dock below the map; the map canvas is packed after the dock to prevent it from covering the controls.
- Native replay-window minimize/maximize controls and an explicit fullscreen toggle.
- On-demand map color guide instead of a permanent legend overlay.
- Higher-DPI rendering and Windows DPI awareness.
- Windows PyInstaller build scripts that create a desktop shortcut.

See [README_CN.md](README_CN.md) for full Chinese installation and usage instructions.

Run the source version on Windows:

```powershell
run_windows.bat  # automatically prepares the environment on first launch
# or run setup_windows.bat first
```

Build a desktop EXE and shortcut on Windows:

```powershell
build_windows_exe.bat
```

Create a desktop shortcut for the source launcher (no EXE build required):

```bat
create_desktop_shortcut.bat
```

Import a batch CSV, an experiment Run root, or an experiment ZIP. In **实验明细**, double-click a Run row to open its global map and both agents' private exploration views. Select exactly two rows and click **比较选中实验** to open synchronized side-by-side global maps with one shared round slider; a successful run freezes at its meeting frame. A/B private views continuously auto-fit as their explored areas grow. The previous 2–4-run conditions/metrics table remains available through **比较条件与指标**.


### GOD baseline import compatibility (v2.2.4)

- GOD baseline import recognizes handedness-decorated IDs such as `god_R` / `god_L` and `god_bfs_oracle_R` / `god_bfs_oracle_L`, in addition to canonical GOD IDs.
- GOD CSV import reads movement/rendezvous rules and JSON `model_assumptions` when present; legacy lightweight-verification CSVs without rule columns use the current model v1.1 defaults.
- Loading a batch CSV automatically extracts GOD/GOD rows into the baseline index while retaining them as ordinary experiment records.
- Legacy verification CSV rows receive stable `run_id` values from `case_name` when no `run_id` column exists.
- ZIP import now supports compact batch/verification summary CSVs as well as full Run folders, and automatically extracts GOD/GOD baselines from GOD summary CSVs.
