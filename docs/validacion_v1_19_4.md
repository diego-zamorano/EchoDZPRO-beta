# Validation v1.19.4

Python 3.13.5; core regression: 453 passed, 4 skipped (46.75 s).
Optional real Bubbles TXT and exact SonarDZPRO v3.122 ZIP checks enabled and passed.
Both available RSD copies were shorter than the previously verified original sizes;
the four optional RSD checks were not run. No real RSD import claimed for this release.
Eight new non-GUI basemap geometry tests passed. The inventory and basemap subset
was repeated after the final matrix changes: 15 passed.
All 83 Python source files compile. 40 Qt tests pending: PySide6/PyQtGraph absent
in this environment. Final GUI-only adjustments were syntax checked, not executed.
The live OSM tile requests, resizing, menu controls and per-row controls require
Windows testing. No network map download was performed here. OSM is initially off
for privacy and can be enabled from Location Map; track-only navigation is retained.
