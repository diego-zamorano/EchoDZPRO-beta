"""Compare a packaged Windows reader with the source launcher on local data."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def main(executable, *inputs):
    exe = Path(executable).resolve(strict=True)
    source = Path(__file__).resolve().parents[1] / "EchoDZPRO.py"
    win = Path(os.environ["SystemRoot"])
    env = {k: os.environ[k] for k in ("SystemRoot", "TEMP", "TMP", "USERPROFILE",
                                      "LOCALAPPDATA", "APPDATA") if k in os.environ}
    env.update(PATH=f"{win / 'System32'};{win}", PROJ_NETWORK="OFF")
    if not inputs:
        raise ValueError("Supply local RSD or TXT inputs")
    with tempfile.TemporaryDirectory(prefix="EchoDZPRO beta ") as cwd:
        for name in inputs:
            path = Path(name).resolve(strict=True)
            flag = {".rsd": "--decode-rsd", ".txt": "--decode-txt"}[path.suffix.lower()]
            initial = digest(path)
            args = [flag, str(path)]
            ref = subprocess.check_output([sys.executable, str(source), *args], cwd=cwd, timeout=300)
            result = subprocess.check_output([str(exe), *args], cwd=cwd, env=env, timeout=300)
            if initial != digest(path) or json.loads(result) != json.loads(ref):
                raise RuntimeError(f"Source or summary mismatch for {path.name}")
            print(path.name, "SHA-256 preserved and JSON matched", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
