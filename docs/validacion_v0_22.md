# EchoDZPRO 0.22 — Validation and scope

## Executed
- Python core: 550 passed, 37.44 s; Qt modules excluded (PySide6 not installed in validation runtime).
- First run: 544 passed and 5 inventory failures because S03 status changed; synchronized expected milestone statuses, added projected map test, reran the full suite.
- RSD real two-frequency fixture, Dickson Bubbles TXT and original MATLAB reference included in regression.
- All four user-supplied data files decoded independently (no private recordings included in distribution):
  - ReflexW DAT/PAR: 3809 traces × 7920 samples; dt 0.125 ms; projected XY native, CRS unknown.
  - ReflexW 01T/01R: 669 × 3920; dt 0.125 ms; no valid embedded XY.
  - Reflex-exported SGY: 4655 × 7920; dt 0.125 ms; IBM float format 1; projected XY native, CRS unknown.
  - BIN: 8287 × 7920 under explicit assumed 8000 Hz and 7920 samples per trace; no header, geometry requires user confirmation.
- 143 samples per real profile checked against independent byte-offset scalar decoding; 572 total; standalone .epick and project saving executed for each. New synthetic tests also reopen projects, reject mismatched CSV and altered companion headers, verify projected map conversion, decode four SEG-Y sample formats and check budget/cancellation.

## Design
- One seismic Profile representation; imported source is the immutable ORIGINAL baseline even if previously filtered. External filter chain is not recreated or reversed.
- ReflexW parameter companion required, resolved case-insensitively. Both selected companions collapse to one data entry. Companion SHA256 is included in profile reference and checked at save/reopen.
- CSV with same stem is auto-selected; alternate file can be selected in UI when none is found; exact row count and sequential trace numbers if provided. Explicit geographic decimal-degree CSV convention EPSG:4326; optional altitude and UTC; metadata persisted in project. Native projected coordinates retained if no CSV, with CRS only if user supplies it.
- Standard Bubbles TXT retains existing strict trace-header requirements. Legacy Bubbles DAT without PAR retains explicit sample rate workflow. No arbitrary binary-layout guessing. BIN preflight cannot certify a headerless format; explicit options required.
- SEG-Y fixed sampling/constant delay, rev0/1 and codes 1,2,3,5; mixed sampling, other revisions/encodings and unsupported coordinate encodings rejected. Source units are respected; zero XY pair treated as missing. No unknown datum assignment, no automatic UTM zone. Embedded CRS not inferred from custom text.
- ReflexW validated against official format description https://www.sandmeier-geo.de/Download/dataformat.pdf and supplied legacy and modern pairs. Two fixed header layouts and 158-byte trace records, supported sample codes 2 and 3; other variants not claimed. No GPR or airborne import.
- 1 GiB shared project budget retained. Multiple large files may exceed budget; atomic failure preserves existing project. No disk-backed large project implementation yet.
- Qt open dialog, map interaction and graphical picking on new formats still require Windows verification. No real GPS CSV supplied for these profiles; synthetic CSV used. Legacy MAT picking interchange remains limited to full sequential Bubbles TXT/DAT; use .epick for all new sources.
