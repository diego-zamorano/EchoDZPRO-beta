# v1.16 validation and measurement assumptions

- Python 3.13.5. Qt not installed here; 31 Qt tests remain pending on Windows.
- 409 core cases collected: 404 passed, 4 optional real-RSD skipped, one GUI-dependency diagnostic initially failed because of escaped newlines in the Qt source. Fixed syntax and cleanup; 24 affected tests (including diagnostic, inventory and all 11 new geometry tests) passed on rerun. Combined coverage: 405 passed, 4 skipped, not a single final full-suite execution. All 66 Python files compile.
- Initial inventory reverse-link failure fixed; no changes to original reference inventory.
- Real TXT and MATLAB reference tests executed. Available RSD is incomplete; independently extracted first 256 complete records (1,266,816 bytes); import gave 63 pulses in each of four channels. Native sample measurements returned finite results, including shadow height, without modifying original. These clicks were arbitrary samples, not identified real objects or validated heights.
- AB downward: explicit distance axis or native XY / approximate spherical GPS endpoint chord; vertical difference acoustic, no vertical datum. Same-ping needs no GPS.
- SideVu: ground distance sqrt(R²-H²), flat bottom, recorded depth, course-derived heading within 1.5 seconds, minimum 0.5 m displacement. Same ping requires no heading. Shadow H*(1-R1/R2), same ping, R2>H and R2>R1>0. Assumes straight ray and object top; no calibration of 3-byte display interpretation.
- Measurement overlays temporary, not serialized or picked; paired overview display only. GUI and direct MATLAB equivalence pending.
