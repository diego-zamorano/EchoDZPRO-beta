# v0.23 — Universal viewer
Python 3.13.5 Linux. Full core suite: 562 passed in 36.14 s, with real two-frequency RSD, Dickson TXT and reference MATLAB ZIP configured. After final adapter refinements and guarded invalid CRS handling, focused final suite: 12 passed. Qt unavailable; Qt tests not run. Full regression was before final adapter-only refinements and final CRS exception handling. No physical depth calibration against field data. No new raw file data included.

- Default seismic grayscale; symmetric absolute percentile clipping (99), adjustable 50–100. Auto contrast samples at most 65536 values from the displayed frame. Polarity reversal display only.
- TWT remains native. Right depth axis uses centre visible trace; local depth uses trace-specific bottom if selected. If no pick at that trace, depth is unavailable. No vertical datum/elevation inferred.
- Trace-number labels or cumulative along-track distance, displayed on trace-spaced geometry. Native planar XY or declared geographic ellipsoid; no invented distance across missing coordinates. Not true metric resampling.
- AB uses unfolded distance and vertical difference; no cross-trace AB without usable distance. Existing SideVu shadow tool retained exclusively for SideVu.
- Cursor info in status bar with full tooltip. Configurations retained during session only; not in .echo. Wiggle and full depth-domain resampling and Trace Inspector remain future.
