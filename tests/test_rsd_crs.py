import json, zipfile
import pytest
from pyproj import Geod
from echodzpro.rsd_crs import validate_rsd_crs,effective_rsd_crs
from echodzpro.readers.rsd_project import import_many,reopen_rsd
from echodzpro.projects import save_project,ProjectError
from echodzpro.projects.storage import fingerprint
from echodzpro.exports import export_track
from echodzpro.measurements import endpoint,measure_ab
from test_rsd_project import files

@pytest.mark.parametrize("value",["EPSG:32718","EPSG:4979","EPSG:4978","bad",42,""])
def test_invalid(value):
    with pytest.raises(ValueError):validate_rsd_crs(value)

@pytest.mark.parametrize("value",["EPSG:4326","EPSG:4248",None])
def test_roundtrip(tmp_path,value):
    project=import_many(files(tmp_path)).project
    profile=project.entries[0].profile
    before=fingerprint(profile)
    assert project.rsd_crs=="EPSG:4326" and effective_rsd_crs(profile,project)=="EPSG:4326"
    h=project.history()
    h.apply("add",lambda c:c.add())
    project.set_rsd_crs(value)
    assert h.can_undo and fingerprint(profile)==before and profile.coordinates.crs is None
    path=save_project(project,tmp_path/"project.echo")
    restored=reopen_rsd(path).project
    assert restored.rsd_crs==value and restored.rsd_crs_origin=="user selected"
    assert len(restored.entries[0].catalog.horizons)==2
    assert fingerprint(restored.entries[0].profile)==before

def test_legacy_and_invalid(tmp_path):
    project=import_many(files(tmp_path)).project
    path=save_project(project,tmp_path/"project.echo")
    d=json.loads(path.read_text())
    d["rsd_crs"]="EPSG:32718"
    path.write_text(json.dumps(d))
    with pytest.raises(ProjectError):reopen_rsd(path)
    d["schema"]=2
    del d["rsd_crs"],d["rsd_crs_origin"]
    path.write_text(json.dumps(d))
    assert reopen_rsd(path).project.rsd_crs=="EPSG:4326"

def test_export_and_measure(tmp_path):
    project=import_many(files(tmp_path)).project
    p=project.entries[0].profile
    source=effective_rsd_crs(p,project)
    out=export_track(p,tmp_path/"gps.zip",source_crs=source,source_crs_origin="project RSD default interpretation")
    with zipfile.ZipFile(out) as z:
        meta=json.loads(z.read("metadata.json"))
        assert meta["source_crs"]=="EPSG:4326" and meta["source_crs_origin"]=="project RSD default interpretation"
        assert "pings.prj" in z.namelist()
    c=p.coordinates
    expected=Geod(ellps="WGS84").inv(c.x[0],c.y[0],c.x[1],c.y[1])[2]
    r=measure_ab(p,endpoint(p,0,0),endpoint(p,1,0),source_crs=source)
    assert r.horizontal_m==pytest.approx(expected)
    assert "EPSG:4326" in r.method
