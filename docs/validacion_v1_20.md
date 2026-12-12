# v1.20 validation

Python 3.13.5, Linux. Final core regression: 516 passed in 40.85 s, no failures or skips; real RSD 12MAR24-1254-02.RSD, real Dickson Bubbles TXT and original MATLAB inventory provided externally. 15 new TXT tests passed, including full amplitude equality with the independent test adapter. Initial regression interrupted after launcher timing failures while the host's unrelated spreadsheet startup hook ran; rerun with that hook disabled passed. No application startup dependency modifications.
44 Qt tests (including the new mixed import and toolbar regression) not executed: PySide6 unavailable. Windows GUI and MATLAB runtime comparison pending. Real four-channel RSD not used.
