"""Bounded test launcher. Run from the installed environment."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
QT_TESTS = ("tests/test_qt_probe.py", "tests/test_qt_main.py")

def run_stage(args, timeout):
    print("\nValidation stage:", " ".join(args), flush=True)
    try:
        return subprocess.run([sys.executable, *args], cwd=ROOT, timeout=timeout).returncode
    except subprocess.TimeoutExpired:
        print(f"ERROR: validation stage exceeded {timeout} seconds; child terminated.", flush=True)
        return 124

def main():
    args=["-m","pytest","-v","--tb=short","-o","faulthandler_timeout=60"]
    core=run_stage(args+["--ignore="+x for x in QT_TESTS],900)
    # Run both stages even if the core fails, for actionable diagnostics.
    gui=run_stage(args+list(QT_TESTS),300)
    smoke=run_stage(["EchoDZPRO.py","--smoke-gui"],30) if gui==0 else 1
    print(f"Validation stages: core={core}; Qt={gui}; smoke={smoke}",flush=True)
    return 0 if core==gui==smoke==0 else 1

if __name__=="__main__":
    raise SystemExit(main())
