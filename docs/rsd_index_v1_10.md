# v1.10 — Structural Garmin RSD index

Reference: SonarDZPRO v3.122 `indexRSD.m`, `fieldsAt.m`, `fixed.m`, `value.m`, `varint.m`, `readUIntLE.m`, `channelDescription.m`. The independent verification scan follows those byte-structure rules; MATLAB itself was not executed.

- File header at 0, first record at 20480. Header and record magic, footer magic, footer length and bounds must agree. All positions are zero-based.
- Index rows preserve physical byte offset, record length, payload offset, raw channel/beam/sample/time values and byte count; -1 means absent. Status 0 empty, 1 structurally plausible supported beam/payload, 2 unknown. Unknown groups are reported separately; no inferred modality or frequency.
- A channel summary groups by native channel and beam, not by role/frequency. Repeated timestamps and variable sample counts/widths are retained. No scientific validation of amplitudes yet.
- Read-only bounded ByteSource windows, cooperative cancellation, default packed index cap 64 MiB (temporary immutable copy and summary overhead are additional). SHA-256 is calculated on a second pass. The source must remain unchanged during use. Strict rejection of corruption, no partial index returned.
- CLI: `.venv\\Scripts\\python.exe EchoDZPRO.py --index-rsd "C:\\Data\\Recording.RSD"` from project directory.
- Regression on Python 3.13.5 Linux: 357 passed, 2 Qt modules skipped (25 Qt cases), 40.60 s. Includes 22 new RSD cases and all opt-in real-source/reference cases. Windows v1.09 prior user log: 329 core, 25 Qt, 6 optional skips, smoke OK. v1.10 Windows not tested.
- Current mounted acquisition is 325419008 bytes, SHA-256 af98ae0901098234b0fed906b5f3658444b1a98de6c48b9eb1e920b55dbebf29. Strict index rejects it at byte 325415005. Independent scan found 66020 complete records (4 empty, 0 unknown); channels 20/1: 16855, 9/4: 16867, 11/2: 16147, 13/3: 16147. Exact temporary complete-prefix copy accepted and matched these counts. Source unchanged. Not proof of original file corruption: earlier full copy was larger, and full-file acceptance remains pending. Test data and derived copy are not distributed.
- v1.11: amplitudes, frequency and transducer metadata, range, coordinates, depth, time and synchronization. GUI still only candidate inspection and synthetic profiles.
