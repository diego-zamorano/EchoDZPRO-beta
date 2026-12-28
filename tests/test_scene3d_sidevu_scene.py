import hashlib
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from echodzpro.scene3d.sidevu_scene import prepare_sidevu_scene


def test_visible_processing_and_scene_membership(monkeypatch):
    import numpy as np
    from rasterio.transform import from_origin
    from echodzpro.domain import SourceIdentity
    from echodzpro.exports import Plan
    from echodzpro.processing import Stack
    import echodzpro.scene3d.sidevu_scene as module
    src=SourceIdentity('a'*64,'rsd:11:2'); other=SourceIdentity('b'*64,'rsd:11:2')
    stack=Stack().add('Gain',2)
    profile=SimpleNamespace(source=src,amplitude_unit='raw')
    entries=[SimpleNamespace(profile=profile,path=Path('line.rsd'),processing=stack),
             SimpleNamespace(profile=SimpleNamespace(source=other,amplitude_unit='raw'),path=Path('other.rsd'),processing=Stack())]
    scene=SimpleNamespace(origin_lon=0.,origin_lat=0.,local_crs='EPSG:3857',tracks=[SimpleNamespace(source=src)])
    calls=[]
    monkeypatch.setattr(module,'side_of',lambda p:'Port')
    def projection(profile,**kwargs):
        calls.append(kwargs)
        return Plan(np.array([[1.,float('nan')],[2.,3.]]),from_origin(0,2,1,1),'EPSG:3857',{'depth_method':'recorded bottom'})
    monkeypatch.setattr(module,'project_sidevu',projection)
    result=prepare_sidevu_scene(scene,entries,{src:'EPSG:4326',other:'EPSG:4326'})
    assert len(calls)==1 and calls[0]['processing'] is stack
    item=result.groups[0][0]
    assert item['data_layer']=='PROCESSED' and item['processing']==stack.dump()


def test_selected_picking_is_passed_to_projection(monkeypatch):
    import numpy as np
    from rasterio.transform import from_origin
    from echodzpro.domain import SourceIdentity
    from echodzpro.exports import Plan
    from echodzpro.processing import Stack
    import echodzpro.scene3d.sidevu_scene as module
    src=SourceIdentity('c'*64,'rsd:11:2');profile=SimpleNamespace(source=src,amplitude_unit='raw')
    entry=SimpleNamespace(profile=profile,path=Path('line.rsd'),processing=Stack())
    scene=SimpleNamespace(origin_lon=0.,origin_lat=0.,local_crs='EPSG:3857',tracks=[SimpleNamespace(source=src)])
    catalog=SimpleNamespace(profile=profile);calls=[]
    monkeypatch.setattr(module,'side_of',lambda p:'Port')
    def projection(profile,**kwargs):
        calls.append(kwargs)
        return Plan(np.ones((2,2)),from_origin(0,2,1,1),'EPSG:3857',
                    {'depth_method':'P2 nearest unique clock match','depth_source':'rsd:0:0','depth_horizon_name':'Floor'})
    monkeypatch.setattr(module,'project_sidevu',projection)
    result=prepare_sidevu_scene(scene,[entry],{src:'EPSG:4326'},bottom_selection=(catalog,2,40.))
    assert calls[0]['catalog'] is catalog and calls[0]['horizon_id']==2 and calls[0]['picking_tolerance_ms']==40.
    item=result.groups[0][0]
    assert item['depth_horizon_name']=='Floor' and item['depth_source']=='rsd:0:0'


def test_manual_picking_never_crosses_recordings_with_same_filename(monkeypatch):
    import numpy as np
    from rasterio.transform import from_origin
    from echodzpro.domain import SourceIdentity
    from echodzpro.exports import Plan
    from echodzpro.processing import Stack
    import echodzpro.scene3d.sidevu_scene as module
    entries=[]
    for digest in ('a'*64,'b'*64):
        for side in ('Port','Starboard'):
            source=SourceIdentity(digest,side)
            profile=SimpleNamespace(source=source,amplitude_unit='raw',side=side)
            entries.append(SimpleNamespace(profile=profile,path=Path('same.RSD'),processing=Stack()))
    scene=SimpleNamespace(origin_lon=0.,origin_lat=0.,local_crs='EPSG:3857',
        tracks=[SimpleNamespace(source=entries[0].profile.source),SimpleNamespace(source=entries[2].profile.source)])
    catalog=SimpleNamespace(profile=entries[0].profile); calls=[]
    monkeypatch.setattr(module,'side_of',lambda p:p.side)
    def projection(profile,**kwargs):
        calls.append((profile.source.sha256,kwargs['catalog']))
        info={'depth_method':'recorded bottom'}
        if kwargs['catalog'] is not None:
            info.update(depth_method='P2 nearest unique clock match',depth_source='source',depth_horizon_name='Floor')
        return Plan(np.ones((2,2)),from_origin(0,2,1,1),'EPSG:3857',info)
    monkeypatch.setattr(module,'project_sidevu',projection)
    result=prepare_sidevu_scene(scene,entries,{e.profile.source:'EPSG:4326' for e in entries},
                                bottom_selection=(catalog,2,40.))
    assert len(result.groups)==2 and all(len(group)==2 for group in result.groups)
    assert all(cat is catalog if digest=='a'*64 else cat is None for digest,cat in calls)
    assert {item['recording_id'] for group in result.groups for item in group}=={'a'*64,'b'*64}


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_RSD'),reason='Real RSD not configured')
def test_real_sidevu_scene_both_channels_and_hash(tmp_path):
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.projects import Entry
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    profiles=[next(e.profile for e in project.entries if e.profile.source.stream==s)
              for s in ('rsd:11:2','rsd:13:3')]
    entries=[Entry.create(str(i),path,p) for i,p in enumerate(profiles)]
    scene=SimpleNamespace(origin_lon=-73.,origin_lat=-50.,local_crs='EPSG:32718',
                          tracks=[SimpleNamespace(source=profiles[0].source)])
    result=prepare_sidevu_scene(scene,entries,{p.source:'EPSG:4326' for p in profiles},max_points=40000)
    assert len(result.groups)==1 and {x['side'] for x in result.groups[0]}=={'Port','Starboard'},result.warnings
    assert sum(len(x['points']) for x in result.groups[0])<=40000
    assert all(x['depth_method']=='recorded bottom' and 'Relative' in x['vertical_reference'] for x in result.groups[0])
    assert all(x['data_layer']=='ORIGINAL' and x['processing'] is None for x in result.groups[0])
    from echodzpro.domain.profile import Modality
    from echodzpro.picking.rsd import recorded_bottom_updates
    downward=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    catalog=downward.catalog.edit_bottom(recorded_bottom_updates(downward.catalog))
    chosen=prepare_sidevu_scene(scene,entries,{p.source:'EPSG:4326' for p in profiles},
                               max_points=40000,bottom_selection=(catalog,1,40.))
    assert len(chosen.groups)==1 and len(chosen.groups[0])==2,chosen.warnings
    assert all(x['depth_method']=='P1 nearest unique clock match' and x['depth_source']==downward.profile.source.stream
               and x['picking_time_tolerance_ms']==40. for x in chosen.groups[0])
    assert digest()==before
