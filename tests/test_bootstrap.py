"""Startup tests without Tk/Qt; verify installer decisions and process handoff."""
import io
import os
from pathlib import Path
import sys
import subprocess
import pytest
import Bootstrap_EchoDZPRO as b

@pytest.fixture
def folder(tmp_path):
    (tmp_path/"requirements-core.txt").write_text("numpy==2.3.5\ncolorama==0.4.6; sys_platform == 'win32'\n")
    (tmp_path/"requirements.txt").write_text("-r requirements-core.txt\nPySide6==6.8.3\n")
    return tmp_path

def test_pins(folder):
    assert b.required_pins(folder,"win32")=={"numpy":"2.3.5","colorama":"0.4.6","PySide6":"6.8.3"}
    assert "colorama" not in b.required_pins(folder,"linux")
    (folder/"requirements.txt").write_text("numpy==1\n")
    with pytest.raises(ValueError,match="Conflicting"): b.required_pins(folder)

@pytest.mark.parametrize("case",["ready","first","missing","repair","pip_bad","bad_python","bad_venv","install_fail"])
def test_environment(folder,case):
    exe=b.venv_python(folder,"win32")
    if case!="first":
        exe.parent.mkdir(parents=True)
        exe.touch()
    calls=[]; stages=[]
    state={"installed":case not in ("first","missing","install_fail"),"checked":False}
    def run(args,log,timeout):
        args=[str(x) for x in args]; calls.append(args)
        if args[1:]==["-c",b.CHECK]:
            return int((case=="bad_python" and args[0]=="base") or (case=="bad_venv" and args[0]==str(exe)))
        if args[1:3]==["-m","venv"]:
            exe.parent.mkdir(parents=True);exe.touch();return 0
        if args[1:3]==["-c",b.PINS]:return int(not state["installed"])
        if args[1:4]==["-m","pip","check"]:
            if case=="pip_bad" and not state["checked"]:
                state["checked"]=True;return 1
            return 0
        if args[1:4]==["-m","pip","install"]:
            if case=="install_fail":return 1
            state["installed"]=True
            return 0
        return 0
    invoke=lambda:b.ensure_environment(lambda *x:stages.append(x),io.StringIO(),root=folder,runner=run,
                                        base_python="base",platform="win32",repair=case=="repair")
    if case in ("bad_python","bad_venv","install_fail"):
        with pytest.raises(RuntimeError):invoke()
    else:
        assert invoke()==exe
        assert stages[-1][1]==85
    installs=[a for a in calls if a[1:4]==["-m","pip","install"]]
    assert len(installs)==int(case in ("first","missing","repair","pip_bad","install_fail"))
    assert sum(a[1:3]==["-m","venv"] for a in calls)==int(case=="first")
    if case=="repair":assert "--force-reinstall" in installs[0]
    assert not any(b.PROBE_IMPORT in a for a in calls)

@pytest.mark.parametrize("case",["ready","failure","timeout"])
def test_handoff(tmp_path,monkeypatch,case):
    monkeypatch.setattr(b,"ROOT",tmp_path)
    code={"ready":"from pathlib import Path\nimport os\nPath(os.environ['ECHODZPRO_BOOTSTRAP_READY']).write_text('ready')",
          "failure":"raise SystemExit(7)",
          "timeout":"import time;time.sleep(60)"}[case]
    (tmp_path/"EchoDZPRO.py").write_text(code)
    stages=[]
    with (tmp_path/"log.txt").open("w") as log:
        if case=="ready":
            b.launch_qt(sys.executable,lambda *x:stages.append(x),log,timeout=5)
            assert stages[-1][1]==100
        else:
            with pytest.raises(RuntimeError,match="code 7" if case=="failure" else "timed out"):
                b.launch_qt(sys.executable,lambda *x:stages.append(x),log,timeout=.5 if case=="timeout" else 5)

def test_single_bat():
    assert not (b.ROOT/"Setup_EchoDZPRO.bat").exists()
    assert "Bootstrap_EchoDZPRO.py" in (b.ROOT/"Start_EchoDZPRO.bat").read_text()
    assert (b.ROOT/"echodzpro/ui/sonar_symbol.png").is_file()

@pytest.mark.parametrize("actual,required,ok",[
    ("2026.5.20","2026.05.20",True),
    ("2026.05.20","2026.5.20",True),
    ("1.2","1.2.0",True),
    ("2026.5.21","2026.05.20",False),
    ("1.2rc1","1.2",False),
    ("1.2+local","1.2",False),
    ("broken","1.2",False),
    (None,"1.2",False),
])
def test_version_verifier_real_subprocess(tmp_path,actual,required,ok):
    import json
    name="echodzpro-fake-certifi"
    if actual is not None:
        info=tmp_path/"echodzpro_fake_certifi-1.dist-info"
        info.mkdir()
        (info/"METADATA").write_text(f"Metadata-Version: 2.1\\nName: {name}\\nVersion: {actual}\\n".replace("\\n","\n"))
    env=dict(os.environ,PYTHONPATH=str(tmp_path))
    result=subprocess.run([sys.executable,"-c",b.PINS,json.dumps({name:required})],
                          env=env,capture_output=True,text=True,timeout=30)
    assert result.returncode==int(not ok),result.stderr+result.stdout
    if not ok: assert name in result.stdout
    else: assert not result.stdout.strip()

def test_missing_packaging_initial_install():
    import json
    result=subprocess.run([sys.executable,"-S","-c",b.PINS,json.dumps({"certifi":"2026.05.20"})],
                          capture_output=True,text=True,timeout=30)
    assert result.returncode==1
    assert "installation needed" in result.stdout


@pytest.mark.parametrize("case",["pass","failure","timeout","oserror"])
def test_diagnostic_isolates_imports(case):
    calls=[]; stages=[]
    def runner(args,log,timeout):
        calls.append(args[-1])
        assert 0 < timeout <= 15
        if args[-1]=="rasterio":
            if case=="failure": return 7
            if case=="timeout": raise subprocess.TimeoutExpired(args,timeout)
            if case=="oserror": raise OSError("missing executable")
        return 0
    result=b.diagnose_imports("python",lambda *x:stages.append(x),io.StringIO(),runner=runner)
    if case=="pass":
        assert calls==list(b.RUNTIME_MODULES)
        assert "imports passed" in result
    else:
        assert calls[-1]=="rasterio"
        assert "rasterio" in result
        assert "PIL.Image" not in calls
    assert "pytest" not in calls

@pytest.mark.parametrize("failed",[False,True])
def test_start_application_diagnoses_only_on_failure(failed):
    calls=[]
    def launch(*args):
        calls.append("launch")
        if failed: raise RuntimeError("GUI exit")
    def diagnose(*args):
        calls.append("diagnose")
        return "Import failed: rasterio."
    log=io.StringIO()
    if failed:
        with pytest.raises(RuntimeError,match="rasterio"):
            b.start_application("python",lambda *x:None,log,launcher=launch,diagnostic=diagnose)
        assert "GUI exit" in log.getvalue()
    else:
        b.start_application("python",lambda *x:None,log,launcher=launch,diagnostic=diagnose)
    assert calls==(["launch","diagnose"] if failed else ["launch"])

def test_real_import_probe():
    for module,expected in [("math",0),("echodzpro_not_a_real_module",1)]:
        result=subprocess.run([sys.executable,"-X","faulthandler","-u","-c",b.PROBE_IMPORT,module],
                              capture_output=True,text=True,timeout=30)
        assert result.returncode==expected
        assert "Importing "+module in result.stdout
        assert ("Import OK:" in result.stdout)==(expected==0)
