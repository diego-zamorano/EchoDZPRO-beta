# Validation v1.19.6 — Maps, Layers & History

Environment: Python 3.13.5 (Linux); PySide6 and PyQtGraph unavailable.
Core regression: 475 passed, 0 failures, 65.30 seconds. Optional reference ZIP,
real Bubbles TXT and real 12MAR24-1254-02.RSD supplied. The earlier 4-channel
RSD copy was not used. Core tests include 5 new history/provider tests.
The local Python runtime emitted an unrelated spreadsheet warmup diagnostic
at interpreter startup; pytest exited 0.

Qt: 41 expected tests, not executed locally. Validate on Windows.
Satellite tile availability, actual credit rendering and rotated axis appearance
are not verified live. No satellite offline or bulk-download support.
History records import as a non-reversible starting point, picks, horizon
changes, processing and datum. Reopen clears it. Brush/waypoints are not yet
implemented; their future editing commands must register in SessionHistory.
Underlying bounded histories may evict older states; jump then stops safely.
