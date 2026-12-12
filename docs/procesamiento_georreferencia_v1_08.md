# v1.08 — Processing and georeferencing
Reference: MATLAB `sdz361_addSeismicFilterLayer`, `sdz361_refreshSeismicLayerList`, `sdz365_rebuildSeismicLayers`.
- Stack: immutable ordered recipes, max 128 layers, positive persistent IDs, ORIGINAL implicit and protected.
- Operations: gain `y=g*x`, offset `y=x+b`, applied in order only when visible. Boolean visibility/lock; typed finite real values within +/-1e12. Lock protects parameter edits, removal, reorder and crossing; visibility remains independent.
- Derived float64 values; explicit masks and nonfinite/overflow retained as NaN. No spatial filtering or resampling. For the viewer, only selected sample/trace bins are evaluated, so original scientific amplitudes are untouched; fixed original contrast. No full processed scientific export yet.
- Layer history per channel, separate from picking; defaults to 100 recipe commands. Dedicated processing undo/redo buttons. No arrays duplicated in history.
- `.echo` schema 2 stores layer recipes; schema 1 supported with empty stack. Histories session-only. Saving and loading still core API only.
- Location Map: native XY track, gaps preserved, no basemap, no invented CRS. Demo is clearly synthetic. WGS84 transformation API requires explicit 2D geographic/projected CRS and compatible units. No vertical transformation. PyProj 3.7.2 added.
- Validation: 322 passed, two Qt modules skipped (24 Qt cases not executed), Python 3.13.5 Linux. Includes supplied RSD preflight, original MATLAB archive and TXT adapter integration. Actual Windows/Qt, production readers and build remain pending.
- Future: nonpointwise filter operations require evaluation with appropriate sample and trace support and a cancellable worker. No claim of general filter support.
