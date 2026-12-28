import hashlib
import os
from pathlib import Path

import numpy as np
import pytest


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_GPR_TXT')),
                    reason='Native VTK and real Cipreses GPR TXT required')
def test_real_gpr_instrument_relative_render_preserves_source(qtbot):
    from echodzpro.readers.gpr_txt import read_gpr_txt
    from echodzpro.projects import Entry
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window, validate_payload
    path=Path(os.environ['ECHODZPRO_GPR_TXT'])
    def digest():
        with path.open('rb') as stream:
            return hashlib.file_digest(stream,'sha256').hexdigest()
    before=digest()
    # The acquisition report establishes 1024 samples and 80 MHz for this file.
    assert before=='52f7bdebb2b41ee0e1355d45d7f50f70bc4dcbe837539e152d6a6ea55e57358b'
    original=read_gpr_txt(path,samples=1024,dt_ns=12.5,gps_crs='EPSG:4326').profile
    profile=original.take_traces(np.arange(min(32,original.shape[1])))
    entry=Entry.create('gpr-real',path,profile)
    payload=_payload((entry,),{profile.source:'EPSG:4326'},entry.id,
                     radar_options={entry.id:(.168,None,0.)})
    assert validate_payload(payload) is payload
    curtain=payload['curtains'][0]
    assert curtain['radar_mode']=='instrument_relative' and curtain['zero_ns'] is None
    assert 'not physical depth' in curtain['vertical_reference'] and curtain['faces']
    window=create_window(payload);qtbot.addWidget(window);window.show()
    window._vtk_widget.Initialize();window._vtk_widget.GetRenderWindow().Render()
    records=[r for r in window._scene_layers if r[0].parent().text(0)=='Radar instrument-relative']
    assert len(records)==1 and 'not physical depth' in records[0][0].text(0)
    assert records[0][1].GetMapper().GetInput().GetNumberOfPolys()==len(curtain['faces'])
    from test_scene3d_real_pick_helper import assert_curtain_click
    assert_curtain_click(window,entry,payload,'EPSG:4326',records[0][1])
    from dataclasses import replace
    from echodzpro.processing import Stack
    processed_entry=replace(entry,processing=Stack().add('Gain',2))
    processed_payload=_payload((processed_entry,),{profile.source:'EPSG:4326'},entry.id,
        radar_options={entry.id:(.168,None,0.)})
    raw,filtered=processed_payload['curtains']
    assert filtered['data_layer']=='PROCESSED'
    np.testing.assert_allclose(filtered['amplitudes'],np.asarray(raw['amplitudes'])*2)
    assert digest()==before
    window.close()
