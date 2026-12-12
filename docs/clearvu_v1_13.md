# v1.13 ClearVu

## Implementation
ClearVu beam 4 uses the same native unsigned little-endian 16-bit representation and per-ping geometry convention as Traditional beam 1. No 24-bit acoustic assumption. Channel selection and map update use the active profile's own GPS; no nearest-time substitution. The map retains native degrees with unknown datum/CRS. All pulse offsets and original amplitudes remain independent. Mixed sample widths in a channel are not supported.

## Validation
Python 3.13.5 Linux, 379 passed, 4 skipped in 45.71 s (optional real RSD tests omitted from this invocation; real TXT and reference ZIP supplied). Six new core tests, one new Qt test authored; 28 Qt cases pending due to absent PySide6 in the environment. The previous v1.12 Windows log had 368 core + 27 Qt passes, 9 omitted, smoke OK. User confirmed real Traditional graphical import.

Separate real-source check: 311197696-byte mounted 12MAR24-1523-01.RSD, SHA256 c0b6375c5eeb6329d07f09ec73ca7ec01712e6ed73eafd8742fd965da991c5ac. Strict structural index rejected the truncated record at byte 311192951. A temporary exact prefix through that offset was indexed: 63119 complete records. Both downward-looking channels imported together. ClearVu channel 9: 16100 × 2048 samples, 245–275 kHz, 16100 valid ranges and 14944 recorded bottoms. Traditional channel 20: 16090 × 2048 samples, 200 kHz, 16090 valid ranges and 14941 recorded bottoms. Each viewport rendered 1024 × 2048 array and checked first, middle and last native pulses against their original payloads. Both SideVu channels were reported unavailable. Source SHA256 unchanged. No prefix recovery in production. Full original Windows import and MATLAB scientific parity remain pending.

## Decisions
Keep old Traditional-only API; shared GUI importer selects all supported channels ordered by existing channel/beam identity. Current allocation is in RAM, not out-of-core; conservative peak estimate excludes old session, index and GUI overhead. No time/distance affine axis invented for irregular GPS or times; retain index fallback.
