# v1.19.10 — Validation

Base: v1.19.9 ZIP. Python 3.13.5 Linux.
- Core regression: 501 passed, zero failures or skips, 101.65 s.
- Included optional tests with complete 12MAR24-1254-02.RSD, Dickson TXT and SonarDZPRO v3.122 reference.
- Five new non-Qt tests: append preserving original project and histories, per-file channel selection, atomic duplicate/damage/cancel/budget failures, multiple appends and removal, metadata validation.
- 89 Python files compiled successfully.
- Qt unavailable locally. GUI tests, including the new multiple-file viewport restoration test, are pending on Windows.
- The runtime emitted an unrelated spreadsheet warmup diagnostic before pytest; pytest exited 0.
- RSD append tests used synthetic multiple recordings; real RSD regression used one acquisition.
- The total retained-array plus new-import peak estimate remains limited to 1 GiB. No out-of-core storage. Removing files does not delete source files; add/remove are non-reversible history boundaries.
- Viewport state and last channel per recording are session-only. No project schema change.
