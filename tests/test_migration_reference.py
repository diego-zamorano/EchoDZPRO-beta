"""Optional numerical comparison against locally generated MATLAB files."""
import os
from pathlib import Path
import numpy as np
import pytest
from scipy.io import loadmat
from echodzpro.migration import migrate
from echodzpro.seismic_diagnostics import separate


def test_matlab_migration_reference():
    path=os.environ.get("ECHODZPRO_MIGRATION_REFERENCE")
    if not path:
        pytest.skip("Run tests/reference_migration.m and supply its output directory.")
    root=Path(path)
    d=loadmat(root/"reference.mat",simplify_cells=True)
    for k in range(6):
        y=migrate(d["A"],d["dt"],d["x"],d["seg"],
                  velocity=1480 if k<5 else np.arange(1461,1509),aperture=5,
                  method=["stack","kirchhoff"][k%2],
                  model=["zero","absolute","relative"][k//2],
                  offset=0 if k<2 else 2,angle=None if k<2 else 35,antialias=k>=4)
        np.testing.assert_equal(y,d["out"]["case"+str(k)])
    d=loadmat(root/"extra.mat",simplify_cells=True)
    x=np.arange(48)*.5
    seg=np.ones(48,int)
    y=migrate(d["samples"],.000125,x,seg,velocity=1480,aperture=5,
              method="experimental",model="zero",offset=0)
    np.testing.assert_equal(y,d["D"])
    seg[23:]=2
    out=separate(d["A"],.000125,x,seg,radius=3,slope=1,count=5,window_ms=2,
                 threshold=.8,strength=.85,columns=np.arange(1,44),rows=d["st"]["rows"]-1)
    for key,y in zip("BRSM",out):
        np.testing.assert_equal(y,d[key])
