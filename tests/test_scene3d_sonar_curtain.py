from types import SimpleNamespace
import os
import hashlib
from pathlib import Path
import numpy as np
import pytest
from echodzpro.domain.profile import Modality, PingDepth
from echodzpro.scene3d.sonar_curtain import sonar_curtain, prepare_sonar_curtain
from echodzpro.scene3d.geometry import SceneError


def test_native_ping_geometry_and_no_data_holes():
    source=object(); data=np.arange(20,dtype=float).reshape(4,5); mask=np.ones((4,5),dtype=bool)
    mask[1,2]=False
    p=SimpleNamespace(source=source,modality=Modality.TRADITIONAL,shape=data.shape,amplitudes=data,amplitude_unit='raw',
        valid_mask=mask,ping_depth=PingDepth([1,2,3,4,5],[4,5,6,7,8],[4]*5,[3]*5),
        coordinates=SimpleNamespace(horizontal_valid=np.ones(5,dtype=bool)))
    track=SimpleNamespace(source=source,name='sample',positions=np.arange(5),
        points=np.column_stack((np.arange(5),np.zeros(5),np.zeros(5))),segments=((0,5),))
    mesh=sonar_curtain(p,track,reference_z_m=10,vertical_reference='relative')
    assert mesh.vertices[0,2]==pytest.approx(9.) and mesh.vertices[4,2]==pytest.approx(5.)
    assert len(mesh.faces)==16
    result=prepare_sonar_curtain(p,track,reference_z_m=10,vertical_reference='relative')
    assert result['data_layer']=='ORIGINAL' and result['modality']=='Traditional'
    with pytest.raises(SceneError): sonar_curtain(p,track,reference_z_m=0,vertical_reference='')


@pytest.mark.parametrize('seed',range(8))
@pytest.mark.parametrize('order',['C','F'])
def test_tiled_sonar_mask_matches_brute_force_and_never_bridges_nodata(seed,order):
    from echodzpro.scene3d.sonar_curtain import _conservative_cells
    rng=np.random.default_rng(seed);ns,nt=17,71
    mask=np.array(rng.random((ns,nt))>.03,order=order)
    nav=rng.random(nt)>.04
    start=rng.random(nt);end=start+10.
    start[rng.integers(nt)]=np.nan
    counts=rng.integers(4,ns+1,size=nt)
    p=SimpleNamespace(valid_mask=mask,coordinates=SimpleNamespace(horizontal_valid=nav),
                      ping_depth=SimpleNamespace(start=start,end=end,counts=counts))
    rows=np.array([0,2,6,10,16]);traces=np.array([0,4,12,24,36,45,55,70])
    cols=np.arange(len(traces));run=np.array([0,0,0,0,36,36,36,36])
    expected=np.zeros((len(rows)-1,len(traces)-1),dtype=bool)
    for i in range(len(rows)-1):
        for j in range(len(traces)-1):
            sl=slice(traces[j],traces[j+1]+1)
            expected[i,j]=(run[j]>=0 and run[j]==run[j+1] and nav[sl].all()
                and np.isfinite(start[sl]).all() and np.isfinite(end[sl]).all()
                and (counts[sl]>rows[i+1]).all()
                and mask[rows[i]:rows[i+1]+1,sl].all())
    actual=_conservative_cells(p,rows,traces,run,cols,check=lambda:None)
    np.testing.assert_array_equal(actual,expected)
    with pytest.raises(SceneError,match='working-memory'):
        _conservative_cells(p,rows,traces,run,cols,check=lambda:None,max_work_bytes=1)


def test_tiled_sonar_mask_checks_cancellation():
    from echodzpro.scene3d.sonar_curtain import _conservative_cells
    profile=SimpleNamespace(valid_mask=np.ones((4,4),dtype=bool),
        coordinates=SimpleNamespace(horizontal_valid=np.ones(4,dtype=bool)),
        ping_depth=SimpleNamespace(start=np.zeros(4),end=np.ones(4),counts=np.full(4,4)))
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        _conservative_cells(profile,np.array([0,3]),np.array([0,3]),np.array([0,0]),np.array([0,1]),check=cancel)


def test_sonar_default_renderer_uses_nonnegative_scale():
    pytest.importorskip('vtkmodules')
    from echodzpro.scene3d.curtain_render import build_curtain_actor
    curtain=SimpleNamespace(vertices=np.array([[0.,0.,0.],[1.,0.,0.],[0.,0.,-1.]]),
                            faces=np.array([[0,1,2]]),amplitudes=np.array([0.,10.,20.]),
                            vertical_reference='relative acoustic range')
    actor=build_curtain_actor(curtain,levels=(0.,20.),palette='sonar')
    assert actor.GetMapper().GetScalarRange()==(0.,20.)
    from echodzpro.ui.palettes import palette
    np.testing.assert_allclose(actor.GetMapper().GetLookupTable().GetTableValue(0)[:3],palette('Inferno')[0]/255.)


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_RSD'),reason='Real RSD not configured')
def test_real_sonar_curtain_preserves_source(tmp_path):
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.projects import Entry
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.ui.sidevu import display_counts, RAW3
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as f: return hashlib.file_digest(f,'sha256').digest()
    before=digest()
    project=import_rsd(path,cache_directory=tmp_path).project
    for modality in (Modality.TRADITIONAL,Modality.CLEARVU):
        original=next(e.profile for e in project.entries if e.profile.modality is modality)
        p=original.take_traces(np.arange(min(32,original.shape[1])))
        entry=Entry.create('rsd',path,p)
        scene=build_scene([entry],{p.source:'EPSG:4326'},entry.id,max_points=64)
        track=scene.tracks[0]
        mesh=sonar_curtain(p,track,reference_z_m=0,vertical_reference='relative',max_vertices=4096)
        assert len(mesh.faces)>0 and len(mesh.vertices)<=4096
        ns,nt=p.shape[0],len(track.positions)
        nr=min(ns,max(2,int(np.sqrt(4096*ns/nt)))); nc=min(nt,max(2,4096//nr))
        if nr*nc>4096: nr=4096//nc
        rows=np.linspace(0,ns-1,nr,dtype=np.int64)
        cols=np.linspace(0,nt-1,nc,dtype=np.int64)
        selected=track.positions[cols]
        expected_values=np.asarray(display_counts(p,rows[:,None],selected[None,:]),dtype=float)
        actual_values=mesh.amplitudes.reshape(nr,nc)
        valid=p.valid_mask[np.ix_(rows,selected)]
        np.testing.assert_array_equal(actual_values[valid],expected_values[valid])
        for j,col in enumerate(cols):
            trace=track.positions[col]; geom=p.ping_depth
            if not np.isfinite(geom.start[trace]): continue
            for i,row in enumerate(rows):
                if row>=geom.counts[trace]:
                    assert np.isnan(mesh.vertices[i*nc+j,2]); continue
                expected=-(geom.start[trace]+row*(geom.end[trace]-geom.start[trace])/(geom.counts[trace]-1))
                assert mesh.vertices[i*nc+j,2]==pytest.approx(expected)
        result=prepare_sonar_curtain(p,track,reference_z_m=0,vertical_reference='relative',max_vertices=4096)
        assert result['modality']==modality.value and result['data_layer']=='ORIGINAL'
        assert 'not verified physical depth' in result['vertical_quantity']
        if p.amplitude_unit==RAW3: assert 'unvalidated' in result['amplitude_interpretation']
        from echodzpro.processing import Stack
        from echodzpro.sonar_filters import MEAN
        from echodzpro.ui.viewer import sonar_filtered_samples
        stack=Stack().add(MEAN,(3,)).add('Gain',2)
        processed=sonar_curtain(p,track,reference_z_m=0,vertical_reference='relative',
                                max_vertices=4096,processing=stack)
        expected=sonar_filtered_samples(p,stack,np.broadcast_to(rows[:,None],(nr,nc)),selected,valid)
        np.testing.assert_allclose(processed.amplitudes.reshape(nr,nc),expected,equal_nan=True)
        np.testing.assert_equal(processed.vertices,mesh.vertices)
        np.testing.assert_equal(processed.faces,mesh.faces)
        rendered=prepare_sonar_curtain(p,track,reference_z_m=0,vertical_reference='relative',
                                      max_vertices=4096,processing=stack)
        assert rendered['data_layer']=='PROCESSED' and len(rendered['processing_operations'])==2
    assert digest()==before
