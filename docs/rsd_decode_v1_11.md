# v1.11 — Garmin RSD decoder validation

Reference: SonarDZPRO v3.122 `parseHeaderInfo.m`, `coord.m`, `depth.m`, `indexRSD.m`, `planAmp.m`, `matchPings.m`, `echoRaster.m`. MATLAB was inspected, not executed. No datum, timezone, sound speed or physical amplitude units inferred. Missing metadata explicit; no pulse deletion or forced synchronization.

Architecture: index first; bounded windowed reading; immutable per-pulse raw payload and unsigned code array; no full matrix allocation. Width 2 unsigned LE counts matches `planAmp`. Width 3 only a reversible grouping, not a validated acoustic layout. Legacy 16-bit extraction preserved separately. Invalid ranges do not yield a physical sample axis. Frequencies retain distinct endpoints in Hz and transducer port number; no model inferred.

## Actual regression

Python 3.13.5 Linux: 368 passed, 2 Qt modules skipped (25 cases expected from v1.10), 50.77 s, including reference ZIP and optional acquisitions. 11 added tests, of which 10 synthetic/CLI and 1 real. Qt/Windows tests for this release and manual interface acceptance remain pending. A host spreadsheet runtime warmup printed an unrelated diagnostic before pytest; process exit code 0.

Current RSD mount: 321,748,992 bytes, SHA256 c902991d3b78b4fea89a310a6a53a7fee52013f81476fe89eeb0b013eabdd372. Strict index/decoder reject truncation at 321,743,751. Independent structural scan verified exact complete prefix of 65,271 records including 4 empty. Temporary copy of complete prefix used for regression; no repair or original modification.

| ID/beam | Pulses | Samples | Bytes/N | Frequency Hz | Valid range | GPS pair | Depth present |
|---|---:|---:|---:|---|---:|---:|---:|
| 9/4 | 16668 | 2048 | 2 | 245000–275000 | 16668 | 16668 | 15512 |
| 11/2 | 15971 | 1865 | 3 | 245000–275000 | 15971 | 15971 | 14942 |
| 13/3 | 15970 | 1865 | 3 | 245000–275000 | 15970 | 15970 | 14939 |
| 20/1 | 16658 | 2048 | 2 | 200000 | 16658 | 16658 | 15509 |

All 65,267 acoustic pulses and 127,821,613 groups verified in an additional independent round-trip check: re-encoding every group exactly reproduces raw payload. This validates binary integrity, not physical 24-bit interpretation. 9,986 port references have unique exact target-time matches in starboard at zero tolerance; no claim of one-to-one alignment. Source metadata reports port 3 for all four channels.

Remaining: full original data, additional single/multi-frequency actual files, calibrated SideVu payload interpretation, clock synchronization policy, native GPS datum confirmation, GUI adapter and rendering. Traditional viewer planned v1.12. No acquisitions or private logs bundled.
