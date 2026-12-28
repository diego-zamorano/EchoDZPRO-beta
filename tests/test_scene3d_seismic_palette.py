from types import SimpleNamespace
import numpy as np
from echodzpro.domain.profile import Modality
from echodzpro.scene3d.launch import _curtain_options, _seismic_style
from echodzpro.ui.seismic_display import SeismicDisplay
from echodzpro.ui.palettes import palette, adjusted_levels


def test_seismic_style_keeps_each_file_and_active_levels_separate():
    cfg=SeismicDisplay()
    first=SimpleNamespace(id='a',profile=SimpleNamespace(source='a',modality=Modality.SEISMICS))
    second=SimpleNamespace(id='b',profile=SimpleNamespace(source='b',modality=Modality.SEISMICS))
    state=('Inferno',True,.1,2.,cfg,None,False,5)
    plot=SimpleNamespace(_display_states={('b',False):state},seismic_display=cfg,
                         _palette='Seismic',_palette_inverse=False,_brightness=.2,
                         _contrast=1.5,_levels=(-3.,7.))
    window=SimpleNamespace(plot=plot,session=SimpleNamespace(active=first))
    options=_curtain_options(window,[first,second])
    original=dict(clip=2.,clip_percentile=99.,amplitudes=[-2.,0.,2.])
    active=original.copy(); other=original.copy(); processed=original.copy()
    _seismic_style(active,options['a'][5],use_active_levels=True)
    _seismic_style(processed,options['a'][5],use_active_levels=False)
    _seismic_style(other,options['b'][5],use_active_levels=False)
    assert active['display_levels']==[-3.,7.]
    assert processed['display_levels']==list(adjusted_levels((-2.,2.),.2,1.5))
    assert other['display_levels']==list(adjusted_levels((-2.,2.),.1,2.))
    np.testing.assert_array_equal(other['colors'],palette('Inferno',True))
    assert other['palette_name']=='Inferno' and active['palette_name']=='Seismic'
