"""Isolated synthetic diagnostic for packaged 3D surface GeoTIFF export."""


def run_selftest():
    """Exercise actor transforms, gap preservation, CRS and GeoTIFF read-back."""
    import tempfile
    from pathlib import Path
    import numpy as np
    import rasterio
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkCellArray,vtkPolyData,vtkTriangle
    from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper
    from .section_snapshot import surface_mesh
    from .surface_grid import export_grid

    # Two planar strips, separated by an uncovered pixel; Z=x+2y.
    points=np.array([[0,0,0],[1,0,1],[0,2,4],[1,2,5],
                     [2,0,2],[3,0,3],[2,2,6],[3,2,7]],dtype=float)
    faces=((0,1,2),(1,3,2),(4,5,6),(5,7,6))
    vtk_points=vtkPoints()
    for point in points:vtk_points.InsertNextPoint(*point)
    cells=vtkCellArray()
    for face in faces:
        triangle=vtkTriangle()
        for index,value in enumerate(face):triangle.GetPointIds().SetId(index,value)
        cells.InsertNextCell(triangle)
    data=vtkPolyData();data.SetPoints(vtk_points);data.SetPolys(cells)
    mapper=vtkPolyDataMapper();mapper.SetInputData(data)
    actor=vtkActor();actor.SetMapper(mapper);actor.SetScale(1,1,3);actor.SetPosition(0,0,6)
    vertices,triangles=surface_mesh(actor,3)
    with tempfile.TemporaryDirectory(prefix='echodzpro-surface-check-') as directory:
        path=Path(directory)/'synthetic_surface.tif'
        result=export_grid(vertices,triangles,path,resolution=1,crs='EPSG:32718',
                           vertical_reference='Synthetic relative reference',
                           provenance='Synthetic diagnostic; placement is not surveyed')
        with rasterio.open(path) as src:
            z=src.read(1);qc=src.read(2);tags=src.tags()
            if (src.crs.to_epsg()!=32718 or src.width!=3 or src.height!=2 or
                    not np.array_equal(qc,[[1,0,1],[1,0,1]]) or
                    not np.isnan(z[:,1]).all() or
                    not np.allclose(z[:,[0,2]],[[5.5,7.5],[3.5,5.5]]) or
                    tags.get('vertical_exaggeration_applied')!='false' or
                    tags.get('vertical_reference')!='Synthetic relative reference'):
                raise RuntimeError('Synthetic surface GeoTIFF failed independent verification.')
        if result!={'valid_pixels':4,'conflicting_pixels':0}:
            raise RuntimeError('Synthetic surface GeoTIFF quality counts are inconsistent.')
    return {'result':'PASS','valid_pixels':4,'gap_pixels':2,
            'scope':'Synthetic actor and GeoTIFF round-trip only; not field or scientific validation.'}
