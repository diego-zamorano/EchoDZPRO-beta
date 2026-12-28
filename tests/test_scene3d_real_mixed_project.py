"""One mixed 3D scene using independent real acquisition files."""
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest

pytestmark=pytest.mark.skipif(not all(os.getenv(key) for key in (
    'ECHODZPRO_TEST_3D','ECHODZPRO_TEST_REAL_MIXED','ECHODZPRO_TEST_RSD',
    'ECHODZPRO_TEST_TXT','ECHODZPRO_GPR_TXT','ECHODZPRO_AIR_T')),
    reason='Explicit real mixed-scene inputs and native VTK are required')


def test_real_mixed_curtains_keep_incompatible_vertical_frames_isolated(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox
    from pyproj import Transformer
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.readers.gpr_txt import read_gpr_txt
    from echodzpro.readers.radar_reflex import read_radar
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.ui.palettes import palette,RSD_DEFAULT

    rsd,txt,gpr,air=(Path(os.environ[key]) for key in
        ('ECHODZPRO_TEST_RSD','ECHODZPRO_TEST_TXT','ECHODZPRO_GPR_TXT','ECHODZPRO_AIR_T'))
    sources=(rsd,txt,gpr,air,air.with_suffix('.99R'))
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(path) for path in sources]
    project=import_rsd(rsd,cache_directory=tmp_path).project
    original=next(e.profile for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    profiles=(original,read_bubbles_txt(txt,cache_directory=tmp_path).profile,
              read_gpr_txt(gpr,samples=1024,dt_ns=12.5,gps_crs='EPSG:4326').profile,
              read_radar(air).profile)
    selected=[profile.take_traces(np.arange(min(32,profile.shape[1]))) for profile in profiles]
    entries=[Entry.create(name,path,profile) for name,path,profile in zip(
        ('RSD','Seismic','GPR','Airborne'),(rsd,txt,gpr,air),selected)]
    refs={entry.profile.source:('EPSG:32718' if i==3 else 'EPSG:4326') for i,entry in enumerate(entries)}
    style=(RSD_DEFAULT,palette(RSD_DEFAULT,False).tolist(),None,0.,1.)
    payload=_payload(entries,refs,entries[1].id,basemap_enabled=False,
        curtain_options={entries[1].id:(1500.,None,99.,False)},
        radar_options={entries[2].id:(.168,None,0.),entries[3].id:(.168,None,0.)},
        sonar_options={entries[0].id:style})
    assert len(payload['tracks'])==4
    # Legacy seismic curtain payloads identify their modality by the absence
    # of a modality field; the reader does not invent or alter that schema.
    assert {c.get('modality','Seismics') for c in payload['curtains']}=={'Traditional','Seismics','GPR','Airborne radar'}
    assert all(c['faces'] for c in payload['curtains'])
    for entry in entries:
        track=next(t for t in payload['tracks'] if t['entry_id']==entry.id)
        points=np.asarray(track['points']);positions=np.asarray(track['positions'])
        x,y=Transformer.from_crs(payload['local_crs'],refs[entry.profile.source],always_xy=True).transform(points[:,0],points[:,1])
        tolerance=.002 if refs[entry.profile.source]=='EPSG:32718' else 1e-8
        np.testing.assert_allclose(x,entry.profile.coordinates.x[positions],atol=tolerance,rtol=0)
        np.testing.assert_allclose(y,entry.profile.coordinates.y[positions],atol=tolerance,rtol=0)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    categories=('Seismic curtains','Radar instrument-relative','Airborne instrument-relative','Sonar acoustic range')
    rows={name:next(r for r in window._scene_layers if r[0].parent().text(0)==name) for name in categories}
    # An inactive modality's tooltip must not hide the active seismic curtain.
    assert rows['Seismic curtains'][0].checkState(0)==Qt.CheckState.Checked
    assert rows['Seismic curtains'][1].GetVisibility()
    # Distant acquisitions must not make the active profile microscopic on open.
    camera=window._vtk_renderer.GetActiveCamera()
    bounds=rows['Seismic curtains'][1].GetBounds()
    focal=camera.GetFocalPoint()
    assert all(bounds[i]-1e-3 <= focal[i//2] <= bounds[i+1]+1e-3 for i in (0,2,4))
    for name in categories:
        item,actor,_=rows[name];item.setCheckState(0,Qt.CheckState.Checked)
        assert actor.GetVisibility()
        for other in categories:
            if other!=name:assert not rows[other][1].GetVisibility(),(name,other)
        # Switching between distant acquisition sites must not leave the newly
        # visible curtain outside the current camera view.
        bounds=actor.GetBounds();focal=camera.GetFocalPoint()
        center=[(bounds[i]+bounds[i+1])/2 for i in (0,2,4)]
        extent=max(bounds[i+1]-bounds[i] for i in (0,2,4))
        assert np.linalg.norm(np.asarray(focal)-center)<max(10*extent,5000)
        from echodzpro.scene3d.camera_controls import view_curtain_face_on
        matrix=tuple(actor.GetMatrix().GetElement(i,j) for i in range(4) for j in range(4))
        assert view_curtain_face_on(window._vtk_renderer,window._vtk_widget.GetRenderWindow(),actor)
        assert abs(camera.GetDirectionOfProjection()[2])<1e-7
        assert tuple(actor.GetMatrix().GetElement(i,j) for i in range(4) for j in range(4))==matrix
    # A zoomed-out camera can be farther from its focal point than the
    # separation between the airborne and ground-radar profiles. Switching
    # between incompatible frames must nevertheless fit the newly enabled
    # curtain, rather than leaving the view at the previous location.
    rows['Airborne instrument-relative'][0].setCheckState(0,Qt.CheckState.Checked)
    focal=np.asarray(camera.GetFocalPoint(),dtype=float)
    camera.SetPosition(*(focal+np.array([0.,0.,1.e8])))
    ground=rows['Radar instrument-relative']
    ground[0].setCheckState(0,Qt.CheckState.Checked)
    bounds=ground[1].GetBounds()
    center=np.array([(bounds[i]+bounds[i+1])/2 for i in (0,2,4)])
    assert np.linalg.norm(np.asarray(camera.GetFocalPoint())-center)<1.
    rows['Sonar acoustic range'][0].setCheckState(0,Qt.CheckState.Checked)
    warnings=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:warnings.append(text))
    target=tmp_path/'mixed_real_3d.zip';window._start_scene_export(str(target))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=30000)
    assert not warnings and target.is_file()
    _,parts=load_scene(target)
    exported={meta['group']:meta for meta,_ in parts if meta['group'] in categories}
    assert set(exported)==set(categories)
    assert 'not physical depth' in exported['Radar instrument-relative']['vertical_reference']
    assert 'not physical depth' in exported['Airborne instrument-relative']['vertical_reference']
    assert 'not physical depth' in exported['Sonar acoustic range']['vertical_reference']
    assert 'not water level' in exported['Seismic curtains']['vertical_reference']
    assert exported['Sonar acoustic range']['visible'] and not any(
        exported[group]['visible'] for group in categories if group!='Sonar acoustic range')
    window.close()
    assert [digest(path) for path in sources]==before
