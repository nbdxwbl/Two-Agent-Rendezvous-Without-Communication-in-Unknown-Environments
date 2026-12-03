# Changelog

## v2.2.4
- Fixed GOD baseline import for handedness-suffixed algorithm IDs (`god_R` / `god_L`, oracle variants).
- Read movement and rendezvous assumptions from CSV columns or serialized `model_assumptions`; preserve distinct diagonal-rendezvous semantics.
- Automatically extract GOD/GOD baselines when a batch CSV is imported as experiment data.
- Added stable Run IDs when importing legacy verification CSVs that only contain `case_name` / `scenario_id`.
- Added clearer warnings when a selected CSV contains no recognized GOD/GOD rows or lacks strict matching fields.
- ZIP import now recognizes compact batch/verification summary CSVs in addition to full Run folders and auto-imports GOD baselines found inside.


## v2.2.3
- Added synchronized side-by-side global-map replay for exactly two selected experiment-detail rows, controlled by one shared round slider and playback controls.
- A successful experiment freezes at its terminal meeting frame while the other experiment continues; a green success indicator remains above the frozen map.
- Preserved the previous 2-4-run conditions/metrics comparison as a separate action.
- Made A/B private map views continuously auto-fit to each agent's explored bounding box on every replay update.
- Added regression coverage for synchronized frame clamping and persistent private-view auto-fitting.

## v2.2.2
- Removed all `activate.bat` dependencies from Windows setup and EXE build scripts.
- Added Python Launcher / PATH fallback and incomplete virtual-environment recovery.
- Made `run_windows.bat` auto-prepare dependencies and keep startup errors visible.
- Added a source-launcher desktop shortcut that works before building the EXE.
- Kept EXE shortcut creation after a successful PyInstaller build.

## v2.2.1
- Fixed replay transport controls being pushed out of view by the expanding map canvas.
- Reserved the bottom playback dock and navigation toolbar before packing the map canvas.
- Made the playback dock visually explicit with a labeled frame and clearer start/step/play/end controls.

## v2.2
- Simplified the experiment-detail table and color-coded successful and failed records.
- Added a draggable timeline, playback controls, speed selection, fullscreen views, and on-demand map color guide.
- Improved rendering clarity and Windows DPI awareness.
- Added Windows desktop EXE build and shortcut scripts.
