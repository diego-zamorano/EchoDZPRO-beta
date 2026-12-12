# Validation v1.19.8 — Startup diagnostics

The provided v1.19.7 Windows log confirms all pinned distributions installed and pip check passed, but ends at the grouped library import. It does not establish a failure or identify a particular library.

The normal path now launches the actual GUI process immediately after pin and compatibility checks. Startup output is unbuffered, command exit status and elapsed time are logged, and Python traceback dumps are scheduled while waiting for the readiness signal. On a failed launch, independent runtime-library probes identify the first unsuccessful import, with a per-probe and overall time budget. No automatic reinstall is triggered by a GUI failure.

Linux Python 3.13.5: 491 core tests passed, 0 failed, 0 skipped (35.13 s), including the real dual-frequency RSD 12MAR24-1254-02.RSD, real Bubbles TXT and MATLAB reference ZIP. Five net additional cases compared with v1.19.7 (seven new diagnostic cases replace two obsolete grouped-import cases). All 87 Python source files compiled. Qt/Windows launch was not executed in this environment because PySide6 and PyQtGraph are unavailable. The patch is not a guarantee that an unidentified native Windows import issue is resolved.

Existing v1.19.7 installations may replace only Bootstrap_EchoDZPRO.py with the corrected launcher. Existing dependency pins and scientific/UI code are unchanged.
