from types import SimpleNamespace
import numpy as np
import pytest

pytest.importorskip('vtkmodules')
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.curtain_payload import prepare_curtain
from echodzpro.scene3d.curtain_render import build_curtain_actor
from echodzpro.scene3d.detail_overlay import build_detail_overlay
from echodzpro.scene3d.detail_tiles import prepare_detail_tile
from test_scene3d_detail_tiles import source
from test_scene3d_texture import fixture


def test_detail_overlay_uses_native_mesh_and_unchanged_colour_scale():
    entry,nav,request=source();profile,track=fixture()
    curtain=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,
        vertical_reference='relative',max_vertices=100,max_texture_pixels=1600)
    curtain.update(clip=curtain['source_clip'],colors=[[0,0,255],[255,255,255],[255,0,0]],
                   display_levels=[-800.,800.],display_reversed=False)
    actor=build_curtain_actor(SimpleNamespace(**curtain),clip=curtain['clip'])
    mesh=actor.GetMapper().GetInput();original=mesh.GetNumberOfPoints()
    tile=prepare_detail_tile(entry,nav,request,scale=curtain['texture']['scale'])
    overlay=build_detail_overlay(actor,curtain,tile,request)
    assert overlay.GetMapper().GetInput().GetNumberOfPolys()>0
    assert overlay.GetPickable()==0 and not overlay.GetUseBounds()
    assert overlay.GetTexture() is not None and mesh.GetNumberOfPoints()==original
    assert overlay.GetMapper().GetInput().GetBounds()[0]>=2.
    assert overlay.GetMapper().GetInput().GetBounds()[1]<=22.
    assert np.isnan(profile.amplitudes[5,5])
    with pytest.raises(SceneError,match='identity'):
        build_detail_overlay(actor,curtain,{**tile,'id':'old'},request)
    with pytest.raises(SceneError,match='scale'):
        build_detail_overlay(actor,curtain,{**tile,'scale':tile['scale']*2},request)

