from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.scene3d.terrain_seams import connect_tile_borders


def item(south,west,*,shape=(3,3),bounds=None,offset=0,resolution=30,missing=()):
    h,w=shape
    points=np.column_stack((west+np.tile((np.arange(w)+.5)/w,h),
                            south+1-np.repeat((np.arange(h)+.5)/h,w),np.ones(h*w))).astype(float)
    points[list(missing)]=np.nan
    return (SimpleNamespace(south=south,west=west,resolution_m=resolution),
            SimpleNamespace(bounds=bounds or (west,south,west+1,south+1)),
            SimpleNamespace(shape=shape,vertices=points),offset)


def test_east_neighbours_join_only_fully_valid_border_cells():
    left=item(0,0,missing=(5,))
    right=item(0,1,offset=9)
    faces,unjoined=connect_tile_borders([left,right])
    # One missing middle border vertex prevents both adjacent cells.
    assert faces.shape==(0,3) and unjoined==1
    left=item(0,0,shape=(4,3),missing=(5,))
    right=item(0,1,shape=(4,3),offset=12)
    faces,unjoined=connect_tile_borders([left,right])
    assert faces.shape==(2,3) and unjoined==0
    assert 5 not in faces and set(faces.ravel())=={8,11,18,21}
    vertices=np.concatenate((left[2].vertices,right[2].vertices))
    assert np.all(np.cross(vertices[faces[:,1]]-vertices[faces[:,0]],
                           vertices[faces[:,2]]-vertices[faces[:,0]])[:,2]>0)


def test_north_neighbours_join_with_shared_column_grid():
    south=item(0,0);north=item(1,0,offset=9)
    faces,unjoined=connect_tile_borders([south,north])
    assert faces.shape==(4,3) and unjoined==0
    assert set(faces.ravel())=={0,1,2,15,16,17}
    vertices=np.concatenate((south[2].vertices,north[2].vertices))
    assert np.all(np.cross(vertices[faces[:,1]]-vertices[faces[:,0]],
                           vertices[faces[:,2]]-vertices[faces[:,0]])[:,2]>0)


def test_four_tile_corner_uses_only_valid_aligned_centres():
    tiles=[item(0,0),item(0,1,offset=9),item(1,0,offset=18),item(1,1,offset=27)]
    faces,unjoined=connect_tile_borders(tiles)
    corners=[face for face in faces if len(set(face//9))>=3]
    assert len(corners)==2 and unjoined==0
    assert set(np.asarray(corners).ravel())=={2,9,26,33}
    vertices=np.concatenate([entry[2].vertices for entry in tiles])
    triangles=vertices[np.asarray(corners)]
    assert np.all(np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])[:,2]>0)
    tiles[3]=item(1,1,offset=27,missing=(6,))
    missing_faces,_=connect_tile_borders(tiles)
    assert not any(len(set(face//9))>=3 for face in missing_faces)
    assert 33 not in missing_faces
    tiles[3]=item(1,1,offset=27,resolution=90)
    mismatched_faces,unjoined=connect_tile_borders(tiles)
    assert unjoined>0 and not any(len(set(face//9))>=3 for face in mismatched_faces)


@pytest.mark.parametrize('other',[
    item(0,1,shape=(4,3),offset=9),
    item(0,1,bounds=(1,.01,2,1),offset=9),
    item(0,1,resolution=90,offset=9),
])
def test_mismatched_grids_or_resolutions_remain_separate(other):
    faces,unjoined=connect_tile_borders([item(0,0),other])
    assert faces.shape==(0,3) and unjoined==1


def test_cancellation_propagates():
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        connect_tile_borders([item(0,0),item(0,1,offset=9)],check=cancel)
