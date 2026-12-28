import json
import numpy as np
import pytest
from echodzpro.palette_import import read_palette, save_palette


def test_roundtrip_and_no_overwrite(tmp_path):
    lut=np.arange(256,dtype=np.uint8)[:,None]*np.ones((1,3),dtype=np.uint8)
    target=save_palette(tmp_path,'My palette',lut)
    np.testing.assert_array_equal(read_palette(target),lut)
    with pytest.raises(FileExistsError): save_palette(tmp_path,'My palette',lut)
    with pytest.raises(ValueError): save_palette(tmp_path,'../unsafe',lut)


def test_csv_and_bad_input(tmp_path):
    p=tmp_path/'x.csv'; p.write_text('index,R,G,B\n'+''.join(f'{i},{i},0,255\n' for i in range(256)))
    assert read_palette(p).shape==(256,3)
    p=tmp_path/'bad.json'; p.write_text(json.dumps([[1,2,999]]*256))
    with pytest.raises(ValueError): read_palette(p)
