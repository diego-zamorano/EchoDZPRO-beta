"""Real navigation with synthetic picks: geometry check, not geological validation."""
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_TXT'),reason='Real seismic TXT not configured')
def test_real_navigation_synthetic_parallel_horizons_preserve_source(tmp_path):
    from echodzpro.picking import Pick
    from echodzpro.projects import Entry
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.scene3d.horizon_payload import prepare_horizon
    from echodzpro.scene3d.horizon_surface import interpolate_horizon_surface
    path=Path(os.environ['ECHODZPRO_TEST_TXT'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();profile=read_bubbles_txt(path,cache_directory=tmp_path).profile
    entry=Entry.create('real',path,profile)
    entries=[(profile.key_at(i),Pick(100.)) for i in range(profile.shape[1])]
    catalog=entry.catalog.edit(1,entries)
    scene=build_scene([entry],{profile.source:'EPSG:4326'},entry.id,max_points=512)
    track=scene.tracks[0]
    line=prepare_horizon(catalog,1,track,velocity_m_s=1500.,reference_z_m=0.,vertical_reference='synthetic relative')
    start,end=max(line['segments'],key=lambda segment:segment[1]-segment[0])
    original=np.asarray(line['vertices'][start:end],dtype=float)
    assert len(original)>=3
    # The second line is explicitly synthetic; this checks geometry only.
    direction=original[-1,:2]-original[0,:2]
    assert np.linalg.norm(direction)>0
    normal=np.array([-direction[1],direction[0]])/np.linalg.norm(direction)*20.
    shifted=original.copy();shifted[:,:2]+=normal
    lines=[SimpleNamespace(vertices=a,segments=((0,len(a)),),vertical_reference='synthetic relative')
           for a in (original,shifted)]
    surface=interpolate_horizon_surface(lines,max_edge_m=200.,horizontal_reference=scene.local_crs)
    assert len(surface.faces)>0 and np.allclose(surface.vertices[:,2],-75.)
    assert digest()==before


@pytest.mark.skipif(not (os.environ.get('ECHODZPRO_REAL_MANUAL_TXT') and os.environ.get('ECHODZPRO_REAL_MANUAL_EPICK')),
                    reason='Matching manual seismic picking not configured')
def test_real_manual_horizon_and_synthetic_parallel_preserve_inputs(tmp_path):
    from echodzpro.picking.files import load_picking
    from echodzpro.projects import Entry
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.scene3d.horizons import seismic_horizon
    from echodzpro.scene3d.horizon_surface import interpolate_horizon_surface
    path=Path(os.environ['ECHODZPRO_REAL_MANUAL_TXT']);picking=Path(os.environ['ECHODZPRO_REAL_MANUAL_EPICK'])
    def digest(file):
        with file.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=(digest(path),digest(picking));profile=read_bubbles_txt(path,cache_directory=tmp_path).profile
    catalog=load_picking(profile,picking);entry=Entry.create('real',path,profile)
    scene=build_scene([entry],{profile.source:'EPSG:4326'},entry.id,max_points=1024)
    track=scene.tracks[0]
    line=seismic_horizon(catalog,catalog.active_id,track,velocity_m_s=1500.,reference_z_m=0.,vertical_reference='relative synthetic check')
    start,end=max(line.segments,key=lambda segment:segment[1]-segment[0]);real=line.vertices[start:end]
    assert len(real)>=3
    picks=catalog.project(catalog.active_id)[0]
    np.testing.assert_allclose(real[:,2],-.75*picks[track.positions[start:end]])
    direction=real[-1,:2]-real[0,:2];assert np.linalg.norm(direction)>0
    normal=np.array([-direction[1],direction[0]])/np.linalg.norm(direction)*20.
    shifted=real.copy();shifted[:,:2]+=normal
    lines=[SimpleNamespace(vertices=a,segments=((0,len(a)),),vertical_reference='relative synthetic check')
           for a in (real,shifted)]
    surface=interpolate_horizon_surface(lines,max_edge_m=200.,horizontal_reference=scene.local_crs)
    assert len(surface.faces)>0 and np.ptp(surface.vertices[:,2])>0
    # Independent barycentric check within one face: the second source line
    # is shifted synthetically, so this is not geological validation.
    from echodzpro.scene3d.section import sample_section
    tri=surface.vertices[surface.faces[0]]
    first=np.array([.6,.2,.2])@tri;last=np.array([.2,.6,.2])@tri
    section=sample_section(surface.vertices,surface.faces,first[:2],last[:2],samples=7)
    assert np.all(section.quality==1) and np.all(section.connected)
    np.testing.assert_allclose(section.z_m,np.linspace(first[2],last[2],7),atol=1e-7)
    shifted_surface=surface.vertices.copy();shifted_surface[:,2]+=2.
    second=sample_section(shifted_surface,surface.faces,first[:2],last[:2],samples=7)
    np.testing.assert_allclose(second.z_m-section.z_m,2.,atol=1e-7)
    from echodzpro.scene3d.section_export import export_comparison
    out=tmp_path/'comparison.csv'
    export_comparison([{'name':'manual and synthetic','vertical_reference':'relative','provenance':'test','section':section},
                       {'name':'synthetic shift','vertical_reference':'relative','provenance':'test','section':second}],
                      out,horizontal_reference=scene.local_crs)
    assert out.is_file()
    assert (digest(path),digest(picking))==before
