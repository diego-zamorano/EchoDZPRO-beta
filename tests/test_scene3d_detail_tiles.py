import base64
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import zlib
import numpy as np
import pytest

from echodzpro.projects import Entry
from echodzpro.processing import Stack
from echodzpro.scene3d.detail_tiles import prepare_detail_tile,validate_detail_request,MAX_TEXTURE_PIXELS
from echodzpro.scene3d.curtain_payload import prepare_curtain
from echodzpro.scene3d.geometry import SceneError
from test_scene3d_texture import fixture


def source():
    profile,track=fixture()
    entry=Entry.create('profile','line.txt',profile)
    nav={'entry_id':entry.id,'positions':track.positions.tolist(),
         'segments':[list(segment) for segment in track.segments]}
    request={'id':'request_1','entry_id':entry.id,'layer':'ORIGINAL',
             'rows':[3,23],'traces':[2,22],'width':100,'height':100}
    return entry,nav,request


def pixels(tile):
    return np.frombuffer(zlib.decompress(base64.b64decode(tile['data'])),dtype='<f2').reshape(tile['height'],tile['width'])


def test_original_window_preserves_sample_indices_gap_and_source():
    entry,nav,request=source();before=entry.profile.amplitudes.copy()
    tile=prepare_detail_tile(entry,nav,request,scale=800.)
    image=pixels(tile)
    assert tile['rows']==[3,23,1] and tile['traces']==[2,22,1]
    assert image.shape==(21,21) and np.isnan(image[2,3])
    assert float(image[0,0])*800.==pytest.approx(float(before[3,2]),rel=.001)
    np.testing.assert_array_equal(entry.profile.amplitudes,before)


def test_texture_records_original_index_domain_for_uv_mapping():
    profile,track=fixture()
    payload=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,
        vertical_reference='relative',max_vertices=100,max_texture_pixels=1600)
    assert payload['detail_source']=={'n_samples':40,'n_traces':40,'first_trace':0,'last_trace':39}
    assert 'texture' in payload


def test_processed_window_reuses_existing_stack_and_original_is_unchanged():
    entry,nav,request=source();before=entry.profile.amplitudes.copy()
    entry=replace(entry,processing=Stack().add('Gain',2.));request['layer']='PROCESSED'
    tile=prepare_detail_tile(entry,nav,request,scale=800.)
    assert float(pixels(tile)[0,0])*800.==pytest.approx(float(before[3,2])*2,rel=.001)
    np.testing.assert_array_equal(entry.profile.amplitudes,before)


def test_sampling_is_affine_bounded_and_cancellable():
    entry,nav,request=source();request.update(rows=[0,39],traces=[0,39],width=3,height=4)
    tile=prepare_detail_tile(entry,nav,request,scale=800.)
    for interval,size in ((tile['rows'],tile['height']),(tile['traces'],tile['width'])):
        assert interval[1]==interval[0]+interval[2]*(size-1)
    assert tile['width']*tile['height']<=MAX_TEXTURE_PIXELS
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):prepare_detail_tile(entry,nav,request,scale=800.,check=cancel)


def test_zoom_between_sparse_navigation_vertices_retains_segment_support():
    entry,nav,request=source()
    nav['positions']=[0,20,39];nav['segments']=[[0,3]]
    request.update(rows=[10,20],traces=[8,12],width=5,height=11)
    tile=prepare_detail_tile(entry,nav,request,scale=800.)
    assert tile['traces']==[8,12,1] and np.isfinite(pixels(tile)).all()
    # An interval entirely between separate segments remains absent.
    nav['segments']=[[0,1],[1,3]]
    with pytest.raises(SceneError,match='navigation'):
        prepare_detail_tile(entry,nav,request,scale=800.)


def test_malformed_request_and_wrong_identity_fail_closed():
    entry,nav,request=source()
    for change in ({'id':'bad\nrequest'}, {'rows':[0,40]}, {'width':True}, {'layer':'unknown'}, {'entry_id':'other'}):
        with pytest.raises(SceneError):prepare_detail_tile(entry,nav,{**request,**change},scale=800.)
    with pytest.raises(SceneError):validate_detail_request({**request,'extra':1},entry.profile.shape)


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_DICKSON_LONG'),reason='Real Dickson TXT not configured')
def test_real_dickson_filtered_detail_matches_direct_stack_and_keeps_hash():
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.filters1d import sample_rate
    path=Path(os.environ['ECHODZPRO_TEST_DICKSON_LONG'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest();profile=read_bubbles_txt(path).profile
    stack=Stack().add('FFT Band-pass',(100,700,20))
    entry=replace(Entry.create('dickson',path,profile),processing=stack)
    n=profile.shape[1]
    track={'entry_id':entry.id,'positions':list(range(n)),'segments':[[0,n]]}
    request={'id':'real_filtered','entry_id':entry.id,'layer':'PROCESSED',
             'rows':[100,500],'traces':[1000,1200],'width':201,'height':401}
    tile=prepare_detail_tile(entry,track,request,scale=1000.)
    image=pixels(tile).astype(float)*tile['scale']
    first,last=tile['traces'][:2]
    result=stack.evaluate(profile.amplitudes[:,first:last+1],profile.valid_mask[:,first:last+1],
        fs=sample_rate(profile),records=profile.record_ids[first:last+1],profile=profile)
    expected=result[tile['rows'][0]:tile['rows'][1]+1:tile['rows'][2],::tile['traces'][2]]
    good=np.isfinite(image)&np.isfinite(expected)
    assert good.sum()>100
    np.testing.assert_allclose(image[good],expected[good],rtol=.001,atol=.01)
    assert digest()==before
