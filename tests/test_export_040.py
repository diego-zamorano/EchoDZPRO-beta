import json
import struct
import numpy as np
import pytest
from echodzpro.domain import Axis, Profile, NativeCoordinates
from echodzpro.processing import Stack
from echodzpro.projects import save_project
from echodzpro.readers.rsd_project import reopen_rsd
from echodzpro.readers.seismic_extended import import_extended,read_extended
from echodzpro.readers.io import InvalidRecording, CancellationToken, Cancelled
from echodzpro.segy_export import export_segy
from echodzpro.ui.demo import demo_project


def data():
    a=demo_project()[0].entries[-1].profile
    mask=a.valid_mask.copy()
    mask[15:18,3]=False
    mask[:,5]=False
    x=np.arange(128,dtype=float)+451000
    x[8]=np.nan
    return Profile(source=a.source,modality=a.modality,amplitudes=a.amplitudes,
                   valid_mask=mask,record_ids=np.arange(128)*2+17,
                   sample_axes=[Axis("two_way_time",np.arange(64)*.125+2,"ms")],
                   coordinates=NativeCoordinates(x,x+4000000,x_unit="m",y_unit="m",crs="EPSG:32718"),
                   amplitude_unit="counts")


@pytest.mark.parametrize("filtered",[False,True])
@pytest.mark.parametrize("disk", [False, True])
def test_segy_products(tmp_path,filtered,disk):
    p=data()
    dest=tmp_path/"section.sgy"
    stack=Stack().add("Gain",2).add("Offset",.25) if filtered else None
    export_segy(p,dest,stack=stack)
    with dest.open("rb") as f:
        head=f.read(3600)
        assert struct.unpack_from(">H",head,3216)==(125,)
        assert struct.unpack_from(">H",head,3224)==(5,)
        ext=struct.unpack_from(">H",head,3504)[0]
        meta=json.loads(f.read(3200*ext))
        assert meta["processing"]==(stack.dump() if stack else None)
        header=f.read(240)
        assert struct.unpack_from(">h",header,108)[0]==2
        assert struct.unpack_from(">h",header,88)[0]==1
        factor=abs(struct.unpack_from(">h",header,70)[0])
        assert struct.unpack_from(">i",header,72)[0]/factor==451000
    result=import_extended(dest,cache_directory=tmp_path if disk else None).project
    save_project(result,tmp_path/"section.echo")
    for project in [result,reopen_rsd(tmp_path/"section.echo",mixed=True,cache_directory=tmp_path if disk else None).project]:
        q=project.entries[0].profile
        assert q.coordinates.crs=="EPSG:32718" and q.amplitude_unit=="counts"
        np.testing.assert_equal(p.coordinates.x,q.coordinates.x)
        np.testing.assert_equal(p.record_ids,q.record_ids)
        np.testing.assert_equal(p.valid_mask,q.valid_mask)
        np.testing.assert_equal(p.sample_axes[0].values,q.sample_axes[0].values)
        expected=p.amplitudes*2+.25 if filtered else p.amplitudes
        np.testing.assert_equal(q.amplitudes,np.where(p.valid_mask,expected,0))
    with pytest.raises(FileExistsError):export_segy(p,dest)
    b=bytearray(dest.read_bytes())
    for idx in (8,3603,-1):
        b[idx]^=1
        dest.write_bytes(b)
        with pytest.raises(InvalidRecording):read_extended(dest)
        b[idx]^=1


def test_segy_extension_exceeds_one_source_block(tmp_path):
    from echodzpro.readers.io import Limits

    p = data()
    dest = export_segy(p, tmp_path / "extended.sgy")
    payload = bytearray(dest.read_bytes())
    count = struct.unpack_from(">H", payload, 3504)[0]
    larger_count = Limits().block_bytes // 3200 + 1
    end = 3600 + 3200 * count
    struct.pack_into(">H", payload, 3504, larger_count)
    payload[end:end] = b" " * (3200 * (larger_count - count))
    dest.write_bytes(payload)

    restored = read_extended(dest)
    np.testing.assert_array_equal(restored.record_ids, p.record_ids)
    np.testing.assert_array_equal(restored.valid_mask, p.valid_mask)


def test_cancel_segy(tmp_path):
    token=CancellationToken()
    with pytest.raises(Cancelled):
        export_segy(data(),tmp_path/"cancel.sgy",token=token,progress=lambda *_:token.cancel())
    assert not list(tmp_path.iterdir())


def test_products(tmp_path):
    from test_measurements import profile
    from echodzpro.products import export_interpretation, section_png
    from PIL import Image
    from scipy.io import loadmat
    import csv, zipfile
    section_png(data(),tmp_path/"a.png",palette="SonarDZPRO Seismic",levels=(-1,1))
    with Image.open(tmp_path/"a.png") as im:
        assert im.size==(128,64) and im.getpixel((5,1))[3]==0
    for ext in ("csv","mat","zip","kmz"):
        export_interpretation(profile(),tmp_path/("a."+ext),source_crs="EPSG:32718")
    with (tmp_path/"a.csv").open(encoding="utf-8-sig") as f:
        rows=list(csv.DictReader(f))
        assert [int(r["record_id"]) for r in rows]==[40,80,120]
    assert list(loadmat(tmp_path/"a.mat",simplify_cells=True)["interpretation"]["value"])==[3.]*3
    for ext in ("zip","kmz"):
        with zipfile.ZipFile(tmp_path/("a."+ext)) as z:
            assert json.loads(z.read("metadata.json"))["exported"]==3


def test_single_horizon_density(tmp_path):
    from echodzpro.picking import PickingCatalog,Pick
    from echodzpro.products import export_interpretation
    import zipfile, shapefile, io
    p=data()
    catalog=PickingCatalog(p).add()
    catalog=catalog.edit(2,[(p.key_at(j),Pick(3.)) for j in range(128) if j!=5])
    def write(name,percent):
        path=tmp_path/name
        export_interpretation(p,path,catalog=catalog,horizon_id=2,percent=percent)
        return path
    xyz=np.loadtxt(write("all.txt",100))
    assert xyz.shape==(126,3)
    assert np.all(xyz[:,2]==3)
    np.testing.assert_array_equal(np.loadtxt(write("half.txt",50))[[0,-1]],xyz[[0,-1]])
    with zipfile.ZipFile(write("small.kmz",.1)) as z:
        assert json.loads(z.read("metadata.json"))["exported"]==1
    with zipfile.ZipFile(write("half.zip",50)) as z:
        reader=shapefile.Reader(**{key:io.BytesIO(z.read("points."+key)) for key in ("shp","shx","dbf")})
        assert len(reader)==63 and reader.record(0)["label"].startswith("P2")
    with pytest.raises(ValueError):write("zero.txt",0)
