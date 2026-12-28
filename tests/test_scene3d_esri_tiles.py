from io import BytesIO
from types import SimpleNamespace
from urllib.error import URLError
import numpy as np
import pytest
from PIL import Image
from echodzpro.scene3d.esri_tiles import fetch_mosaic

def test_mosaic_keeps_missing_tile_transparent_and_correct_order():
    buffer=BytesIO(); Image.new('RGB',(256,256),(30,40,50)).save(buffer,format='PNG')
    requests=[]
    def opener(req,timeout):
        requests.append(req.full_url)
        if req.full_url.endswith('/1/1/1'): raise URLError('offline')
        return BytesIO(buffer.getvalue())
    plan=SimpleNamespace(keys=((1,0,1),(1,1,1)),bounds=None,attribution='Esri')
    out=fetch_mosaic(plan,opener=opener)
    assert out.rgba.shape==(256,512,4)
    assert np.all(out.rgba[:, :256, 3]==255)
    assert np.all(out.rgba[:, 256:, 3]==0)
    assert out.missing==((1,1,1),) and len(requests)==2
    assert not out.rgba.flags.writeable

def test_cancellation_is_not_swallowed():
    def cancel(): raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        fetch_mosaic(SimpleNamespace(keys=((0,0,0),),bounds=None,attribution='Esri'),check=cancel)
