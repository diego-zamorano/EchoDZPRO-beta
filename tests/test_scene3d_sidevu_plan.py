from types import SimpleNamespace
import numpy as np
import pytest
from rasterio.transform import from_origin
from echodzpro.exports import Plan
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.sidevu_plan import sidevu_plan_points, sidevu_payload
import os
import hashlib
from pathlib import Path


def test_sidevu_points_preserve_nodata_and_require_reference():
    data=np.array([[1.,np.nan],[3.,4.]])
    plan=Plan(data,from_origin(0,2,1,1),'EPSG:3857',{'depth_method':'recorded bottom'})
    scene=SimpleNamespace(origin_lon=0.,origin_lat=0.,local_crs='EPSG:3857')
    result=sidevu_plan_points(plan,scene,elevation_m=-2.,vertical_reference='relative to transducer')
    np.testing.assert_allclose(result.points,[[.5,1.5,-2.],[.5,.5,-2.],[1.5,.5,-2.]])
    np.testing.assert_array_equal(result.amplitudes,[1.,3.,4.])
    assert result.depth_method=='recorded bottom' and not result.points.flags.writeable
    encoded=sidevu_payload({'Port':result,'Starboard':result})
    assert [item['side'] for item in encoded]==['Port','Starboard']
    assert sum(len(item['points']) for item in encoded)==6
    with pytest.raises(SceneError,match='budget'):
        sidevu_payload({'Port':result,'Starboard':result},max_points=5)
    with pytest.raises(SceneError,match='budget'):
        sidevu_plan_points(plan,scene,elevation_m=0.,vertical_reference='relative',max_points=2)
    with pytest.raises(SceneError,match='reference'):
        sidevu_plan_points(plan,scene,elevation_m=0.,vertical_reference='')


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_RSD'),reason='Real RSD not configured')
def test_real_sidevu_plans_keep_original_and_holes(tmp_path):
    from echodzpro.exports import project_sidevu
    from echodzpro.readers.traditional import import_rsd
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest()
    project=import_rsd(path,cache_directory=tmp_path).project
    scene=SimpleNamespace(origin_lon=-73.,origin_lat=-50.,local_crs='EPSG:32718')
    for stream in ('rsd:11:2','rsd:13:3'):
        profile=next(e.profile for e in project.entries if e.profile.source.stream==stream).take_traces(range(2100,2250))
        plan=project_sidevu(profile,source_crs='EPSG:4326',target_crs='EPSG:32718',resolution=2)
        points=sidevu_plan_points(plan,scene,elevation_m=0.,vertical_reference='relative display plane')
        assert len(points.points)==np.isfinite(plan.data).sum()>0
        np.testing.assert_array_equal(points.amplitudes,plan.data[np.isfinite(plan.data)])
        assert points.depth_method=='recorded bottom'
    assert digest()==before


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_sidevu_render_uses_only_individual_occupied_points():
    from echodzpro.scene3d.sidevu_render import sidevu_actor
    item={'side':'Port','vertical_reference':'relative','depth_method':'recorded bottom',
          'points':[[0,0,0],[2,0,0]],'amplitudes':[1,3]}
    from echodzpro.ui.palettes import palette
    mapper=sidevu_actor(item,vmin=0,vmax=4).GetMapper()
    mesh=mapper.GetInput()
    assert mesh.GetNumberOfVerts()==2 and mesh.GetNumberOfPolys()==0
    np.testing.assert_allclose(mapper.GetLookupTable().GetTableValue(0)[:3],palette('Inferno')[0]/255.)
