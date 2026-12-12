# v1.06 — Main Interface and Common Actions

- `main.ui`: central editable panel; docks and shared QActions created at runtime.
- `session.py`: headless controller, capability gating, dynamic stream labels, independent histories, selection navigation outside Undo/Redo.
- `demo.py`: explicitly synthetic fixtures, not imported RSD. Preview is decimated by indices when large; no calibrated axes, no plot-based interpretation or horizon overlays yet.
- File > Inspect recordings performs bounded preflight only. No decoded profile is added. Open synthetic demo is explicit. No GUI project loading/saving yet; the v1.05 API remains available.
- One channel is one source stream, even if its modality/frequency equals another. Missing frequency is not guessed. SideVu may be one-sided; pairing/geometry is a reader milestone. Duplicate source-stream entries are rejected in the current UI controller; future derived views require a distinct view identity.
- Picking actions (add/delete/rename/color/visibility/lock) call real per-profile History. SideVu disables all; RSD P1 deletion prohibited. Selection is not a history command. A dirty session requires confirmation before close/replacement via menu.
- Processing lists ORIGINAL only; filters/layer engine in v1.08. Settings controls plot background only.
- No radar or 3D. Qt runtime not installed in local environment. Tests cover controller without Qt and include separately authored graphical cases; not considered passed until executed.
