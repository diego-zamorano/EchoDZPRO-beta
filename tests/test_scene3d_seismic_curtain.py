from types import SimpleNamespace
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest
from echodzpro.domain import Axis, Profile, SourceIdentity, NativeCoordinates
from echodzpro.scene3d.seismic_curtain import seismic_curtain
from echodzpro.scene3d.geometry import SceneError


def fixture():
    source=SourceIdentity('a'*64,'test')
    a=np.ones((3,4)); a[1,1]=np.nan
    p=Profile(source=source,modality='Seismics',amplitudes=a,record_ids=np.arange(4),
              amplitude_unit='raw',sample_axes=[Axis('two_way_time',[0,2,4],'ms')])
    t=SimpleNamespace(source=source,positions=np.arange(4),points=np.column_stack((np.arange(4),np.zeros((4,2)))),segments=((0,4),))
    return p,t


def test_explicit_conversion_and_missing_samples():
    p,t=fixture()
    c=seismic_curtain(p,t,velocity_m_s=1500,reference_z_m=10,vertical_reference='relative')
    np.testing.assert_allclose(c.vertices[::4,2],[10,8.5,7])
    assert len(c.faces)==4 and np.isnan(p.amplitudes[1,1])


def test_missing_reference_and_skipped_traces():
    p,t=fixture()
    with pytest.raises(SceneError,match='vertical reference'):
        seismic_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='')
    t.positions=np.array([0,2,3]); t.points=t.points[t.positions]; t.segments=((0,3),)
    c=seismic_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative')
    assert all(not (0 in face%3 and 1 in face%3) for face in c.faces)


def test_bounded_preview_checks_unsampled_interior_data_and_navigation():
    source=SourceIdentity('b'*64,'test')
    amplitudes=np.ones((20,20)); amplitudes[5,5]=np.nan
    x=np.arange(20,dtype=float); x[15]=np.nan
    p=Profile(source=source,modality='Seismics',amplitudes=amplitudes,
              record_ids=np.arange(20),amplitude_unit='raw',
              sample_axes=[Axis('two_way_time',np.arange(20),'ms')],
              coordinates=NativeCoordinates(x,np.zeros(20),x_unit='m',y_unit='m'))
    t=SimpleNamespace(source=source,positions=np.arange(20),
                      points=np.column_stack((np.arange(20),np.zeros((20,2)))),segments=((0,20),))
    c=seismic_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_vertices=25)
    assert len(c.vertices)==25
    # The upper-left block contains the invalid sample; the rightmost blocks
    # cross the invalid navigation coordinate at trace 15.
    assert len(c.faces)==22
    first=c.faces[::2,0]
    assert not any((v//5==1 and v%5==1) or v%5==3 for v in first)
    assert np.isnan(p.amplitudes[5,5])


def test_descending_time_and_source_work_budget_are_rejected():
    p,t=fixture()
    bad=Profile(source=p.source,modality='Seismics',amplitudes=p.amplitudes,
                record_ids=np.arange(4),amplitude_unit='raw',
                sample_axes=[Axis('two_way_time',[4,2,0],'ms')])
    with pytest.raises(SceneError,match='must increase'):
        seismic_curtain(bad,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative')
    with pytest.raises(SceneError,match='work budget'):
        seismic_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_inspected_samples=4)


def test_negative_twt_cells_are_not_rendered():
    p,t=fixture()
    p=Profile(source=p.source,modality='Seismics',amplitudes=np.ones((3,4)),
              record_ids=np.arange(4),amplitude_unit='raw',
              sample_axes=[Axis('two_way_time',[-2,0,2],'ms')])
    c=seismic_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative')
    assert len(c.faces)==6
    assert np.all(c.vertices[np.unique(c.faces),2] <= 0)


def test_cancellation_is_checked_during_source_inspection():
    p,t=fixture()
    calls=[]
    def check():
        calls.append(1)
        if len(calls)==8:
            raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        seismic_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',check=check)


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_TXT'),reason='Real Bubbles TXT not configured')
def test_real_bubbles_curtain_preserves_source(tmp_path):
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.projects import Entry
    from echodzpro.scene3d.geometry import build_scene
    path=Path(os.environ['ECHODZPRO_TEST_TXT'])
    def sha():
        with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
    before=sha()
    original=read_bubbles_txt(path,cache_directory=tmp_path).profile
    p=original.take_traces(np.arange(min(32,original.shape[1])))
    entry=Entry.create('real-txt',path,p)
    scene=build_scene([entry],{p.source:'EPSG:4326'},entry.id,max_points=64)
    t=scene.tracks[0]
    c=seismic_curtain(p,t,velocity_m_s=1500,reference_z_m=0,
                      vertical_reference='Relative zero TWT; no vertical datum',max_vertices=4096)
    assert len(c.faces)>0 and len(c.vertices)<=4096
    assert c.vertices[0,2]==pytest.approx(0.)
    assert c.vertices[-1,2]==pytest.approx(-p.sample_axes[0].values[-1]*1e-3*750)
    nrows=min(p.shape[0],max(2,int(np.sqrt(4096*p.shape[0]/len(t.positions)))))
    ncols=min(len(t.positions),max(2,4096//nrows))
    chosen=np.linspace(0,len(t.positions)-1,ncols,dtype=np.int64)
    np.testing.assert_allclose(c.vertices[:ncols,:2],t.points[chosen,:2])
    sample_rows=np.linspace(0,p.shape[0]-1,nrows,dtype=np.int64)
    traces=t.positions[chosen]
    for index in c.faces[::2,0]:
        row,col=divmod(int(index),ncols)
        assert p.valid_mask[sample_rows[row]:sample_rows[row+1]+1,traces[col]:traces[col+1]+1].all()
        assert p.coordinates.horizontal_valid[traces[col]:traces[col+1]+1].all()
    assert c.amplitudes[0]==pytest.approx(p.amplitudes[0,t.positions[0]])
    assert sha()==before
