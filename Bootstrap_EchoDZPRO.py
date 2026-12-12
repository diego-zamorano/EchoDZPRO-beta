"""Single launcher; only Python standard library required before setup."""
import argparse
import json
import math
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from echodzpro import __version__

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "Startup_Log.txt"
CHECK = "import sys,struct; assert sys.version_info[:3]==(3,13,5) and struct.calcsize('P')==8"
RUNTIME_MODULES = ("PySide6.QtWidgets", "PySide6.QtUiTools", "pyqtgraph", "numpy",
                   "scipy", "pyproj", "rasterio", "PIL.Image", "shapefile")
PROBE_IMPORT = """import importlib, os, sys
os.environ["PYQTGRAPH_QT_LIB"] = "PySide6"
print("Importing", sys.argv[1], flush=True)
importlib.import_module(sys.argv[1])
print("Import OK:", sys.argv[1], flush=True)
"""
START_APP = """import faulthandler, os, runpy, sys, threading, time
from pathlib import Path
ready = Path(os.environ["ECHODZPRO_BOOTSTRAP_READY"])
app = sys.argv[1]
sys.argv = [app]
sys.path.insert(0, str(Path(app).parent))
def stop_dump_when_ready():
    while ready.parent.exists() and not ready.exists():
        time.sleep(0.1)
    faulthandler.cancel_dump_traceback_later()
faulthandler.dump_traceback_later(30, repeat=True)
threading.Thread(target=stop_dump_when_ready, daemon=True).start()
print("Starting application:", app, flush=True)
try:
    runpy.run_path(app, run_name="__main__")
finally:
    faulthandler.cancel_dump_traceback_later()
"""
PINS = """import json,sys,importlib.metadata as m
try:
    from packaging.version import Version, InvalidVersion
except ImportError:
    print('Version comparison requires packaging; dependency installation needed.')
    sys.exit(1)
bad=[]
for name,version in json.loads(sys.argv[1]).items():
    try: actual=m.version(name)
    except m.PackageNotFoundError: actual=None
    try:
        matches=actual is not None and Version(actual)==Version(version)
    except InvalidVersion:
        matches=False
    if not matches: bad.append(f'{name}: {actual} (required {version})')
print('\\n'.join(bad))
sys.exit(bool(bad))
"""

def required_pins(root=ROOT, platform=sys.platform):
    pins={}
    for filename in ("requirements-core.txt","requirements.txt"):
        for raw in (root/filename).read_text(encoding="utf-8").splitlines():
            line=raw.strip()
            if not line or line.startswith(("#","-r ")): continue
            req,sep,marker=line.partition(";")
            if sep:
                if marker.strip()!="sys_platform == 'win32'":
                    raise ValueError(f"Unsupported requirement marker: {marker}")
                if platform!="win32": continue
            name,version=req.strip().split("==")
            if name in pins and pins[name]!=version: raise ValueError(f"Conflicting pins: {name}")
            pins[name]=version
    return pins

def venv_python(root=ROOT, platform=sys.platform):
    return root/".venv"/("Scripts/python.exe" if platform=="win32" else "bin/python")

def command(args, log, timeout):
    args=[str(x) for x in args]
    print("Command:",subprocess.list2cmdline(args),file=log,flush=True)
    started=time.monotonic()
    try:
        code=subprocess.run(args,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                            timeout=timeout,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).returncode
    except subprocess.TimeoutExpired:
        print(f"Command timed out after {timeout}s",file=log,flush=True)
        raise
    print(f"Exit code {code}; elapsed {time.monotonic()-started:.2f}s",file=log,flush=True)
    return code

def ensure_environment(status,log,*,root=ROOT,runner=command,base_python=sys.executable,
                       platform=sys.platform,repair=False):
    exe=venv_python(root,platform)
    status("Checking Python 3.13.5 (64-bit)...",12)
    if runner([base_python,"-c",CHECK],log,30):
        raise RuntimeError("Python 3.13.5 x64 is required.")
    if not exe.is_file():
        status("Creating Python environment...",26)
        if runner([base_python,"-m","venv",str(root/".venv")],log,180):
            raise RuntimeError("Could not create the virtual environment.")
    if runner([exe,"-c",CHECK],log,30):
        raise RuntimeError("Existing .venv is invalid. Rename it and restart.")
    status("Checking installed dependencies...",40)
    pin_cmd=[exe,"-c",PINS,json.dumps(required_pins(root,platform))]
    check_cmd=[exe,"-m","pip","check"]
    pins_bad=runner(pin_cmd,log,30)
    deps_bad=runner(check_cmd,log,60) if not pins_bad else 1
    if repair or pins_bad or deps_bad:
        status("Installing dependencies (internet may be required)...",None)
        install=[exe,"-m","pip","install","--disable-pip-version-check","--no-input","--timeout","30","--retries","3"]
        if repair: install.append("--force-reinstall")
        if runner([*install,"-r",str(root/"requirements.txt")],log,1800):
            raise RuntimeError("Dependency installation failed. Check internet and Startup_Log.txt.")
        status("Verifying installed dependencies...",75)
        if runner(pin_cmd,log,30):
            raise RuntimeError("Dependency version verification failed. See Startup_Log.txt.")
        if runner(check_cmd,log,60):
            raise RuntimeError("Dependency compatibility check failed. See Startup_Log.txt.")
    # The real GUI process verifies runtime imports. Avoid importing native libraries
    # twice and do not make test-only packages a runtime import gate.
    status("Environment ready.",85)
    return exe

def diagnose_imports(exe,status,log,*,runner=command,timeout=15,total_timeout=75):
    """Isolate native imports only after a failed real launch; never reinstall automatically."""
    deadline=time.monotonic()+total_timeout
    for module in RUNTIME_MODULES:
        remaining=deadline-time.monotonic()
        if remaining<=0:
            return "Library diagnostics reached the time limit."
        status(f"Diagnosing {module}...",None)
        try:
            code=runner([exe,"-X","faulthandler","-u","-c",PROBE_IMPORT,module],log,min(timeout,remaining))
        except subprocess.TimeoutExpired:
            return f"Import timed out: {module}."
        except OSError as exc:
            return f"Could not start diagnostic for {module}: {exc}."
        if code:
            return f"Import failed: {module} (exit code {code})."
    return "Individual runtime imports passed; check the application startup traceback."

def start_application(exe,status,log,*,launcher=None,diagnostic=None):
    if launcher is None: launcher=launch_qt
    if diagnostic is None: diagnostic=diagnose_imports
    try:
        launcher(exe,status,log)
    except Exception as exc:
        # Preserve the original failure before running independent probes.
        print(f"Application startup failed: {exc}",file=log,flush=True)
        traceback.print_exc(file=log)
        log.flush()
        result=diagnostic(exe,status,log)
        print(result,file=log,flush=True)
        raise RuntimeError(f"{exc}\\n{result}\\nSee Startup_Log.txt.") from exc

def launch_qt(exe,status,log,*,timeout=180):
    status("Loading EchoDZPRO...",92)
    with tempfile.TemporaryDirectory(prefix="echodzpro-start-") as folder:
        ready=Path(folder)/"ready"
        env=dict(os.environ,ECHODZPRO_BOOTSTRAP_READY=str(ready))
        args=[str(exe),"-X","faulthandler","-u","-c",START_APP,str(ROOT/"EchoDZPRO.py")]
        print("Command:",subprocess.list2cmdline(args),file=log,flush=True)
        proc=subprocess.Popen(args,cwd=ROOT,env=env,
                              stdout=log,stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        deadline=time.monotonic()+timeout
        while not ready.is_file():
            code=proc.poll()
            if code is not None:
                raise RuntimeError(f"EchoDZPRO exited before opening (code {code}). See Startup_Log.txt.")
            if time.monotonic()>=deadline:
                proc.terminate()
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                raise RuntimeError("EchoDZPRO startup timed out. See Startup_Log.txt.")
            time.sleep(.1)
        print("GUI ready signal received.",file=log,flush=True)
        status("Ready",100)

def worker(events,repair=False):
    def status(text,value): events.put(("status",text,value))
    try:
        with (ROOT/".startup.lock").open("a+b") as lock:
            if sys.platform=="win32":
                import msvcrt
                lock.seek(0)
                try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
                except OSError: raise RuntimeError("EchoDZPRO is already starting.") from None
            with LOG.open("a",encoding="utf-8") as log:
                print("\n--- EchoDZPRO",__version__,time.strftime("%Y-%m-%d %H:%M:%S"),"---",file=log,flush=True)
                try: start_application(ensure_environment(status,log,repair=repair),status,log)
                except Exception:
                    traceback.print_exc(file=log)
                    log.flush()
                    raise
        events.put(("done","",100))
    except Exception as exc: events.put(("error",str(exc),None))

def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument("--repair",action="store_true",help="Explicitly reinstall dependencies.")
    args=parser.parse_args(argv)
    try:
        import tkinter as tk
        from tkinter import ttk,messagebox
        window=tk.Tk()
    except Exception as exc:
        print(f"Cannot show startup window: {exc}. Install Python with Tcl/Tk support.",file=sys.stderr)
        return 1
    window.title(f"EchoDZPRO {__version__}")
    window.resizable(False,False)
    w,h=720,396
    window.geometry(f"{w}x{h}+{max(0,(window.winfo_screenwidth()-w)//2)}+{max(0,(window.winfo_screenheight()-h)//2)}")
    canvas=tk.Canvas(window,width=w,height=h,bg="#101e2d",highlightthickness=0)
    canvas.pack(fill="both",expand=True)
    for y in range(h):
        t=y/(h-1)
        canvas.create_line(0,y,w,y,fill="#%02x%02x%02x"%(int(14+6*t),int(25+22*t),int(41+23*t)))
    for row in range(15):
        pts=[(x,216+row*4+13*math.sin(x/79+row*.14)+7*math.sin(x/39+row*.2)) for x in range(0,721,5)]
        canvas.create_line(*[v for pair in pts for v in pair],fill="#235263")
    try:
        symbol=tk.PhotoImage(file=str(ROOT/"echodzpro/ui/sonar_symbol.png"))
        canvas.create_image(360,101,image=symbol)
    except tk.TclError:
        symbol=None
        canvas.create_arc(325,70,395,140,start=210,extent=120,style="arc",outline="#41d6df",width=3)
    canvas.create_text(360,169,text="EchoDZPRO",font=("Segoe UI",36,"bold"),fill="#ecf4fa")
    canvas.create_text(360,207,text="SONAR & SEISMIC INTERPRETATION",font=("Segoe UI",11),fill="#b4c8d5")
    canvas.create_text(360,246,text=f"Version {__version__}",font=("Segoe UI",15,"bold"),fill="#d8edf5")
    stage=canvas.create_text(360,295,text="Starting EchoDZPRO...",font=("Segoe UI",11),fill="#d8edf5")
    bar=ttk.Progressbar(window,length=628,maximum=100,mode="determinate")
    canvas.create_window(360,319,window=bar)
    canvas.create_text(360,348,text="Developed by Diego Zamorano and Andrés Rivera",font=("Segoe UI",11),fill="#b4c8d5")
    canvas.create_text(360,370,text="University of Chile · 2026",font=("Segoe UI",11),fill="#b4c8d5")
    events=queue.Queue()
    result=[1]
    def poll():
        try:
            while True:
                kind,text,value=events.get_nowait()
                if kind=="error":
                    bar.stop()
                    messagebox.showerror("EchoDZPRO startup failed",text+"\n\nLog: "+str(LOG),parent=window)
                    window.destroy()
                    return
                if kind=="done":
                    result[0]=0
                    window.destroy()
                    return
                canvas.itemconfigure(stage,text=text)
                bar.stop()
                if value is None:
                    bar.configure(mode="indeterminate")
                    bar.start(12)
                else: bar.configure(mode="determinate",value=value)
        except queue.Empty: pass
        window.after(80,poll)
    window.protocol("WM_DELETE_WINDOW",lambda: messagebox.showinfo("EchoDZPRO","Startup is in progress. Allow the current operation to finish.",parent=window))
    window.after(100,lambda: threading.Thread(target=worker,args=(events,args.repair),daemon=True).start())
    window.after(100,poll)
    window.mainloop()
    return result[0]

if __name__=="__main__":
    raise SystemExit(main())
