import hashlib
import os
from dataclasses import replace
from pathlib import Path
import numpy as np
import pytest
from echodzpro.domain import Axis,NativeCoordinates,Profile,SourceIdentity
from echodzpro.picking import PickingCatalog,Pick,Provenance
from echodzpro.readers.io import CancellationToken,Cancelled
from echodzpro.vertical_crop import crop_profile,remap_catalog


def profile(modality='Seismics',unit='ms',times=None):
 if times is None:times=np.arange(8,dtype=float)*.125
 samples=np.arange(24,dtype=np.float32).reshape(8,3);mask=np.ones(samples.shape,dtype=bool);mask[3,1]=False
 return Profile(source=SourceIdentity('a'*64,'test:source'),modality=modality,
   amplitudes=samples,valid_mask=mask,record_ids=np.array([4,8,9]),amplitude_unit='counts',
   sample_axes=[Axis('two_way_time',times,unit,'instrument start')],
   trace_axes=[Axis('acquisition_time',[10.,11.,12.],'s','UTC')],
   coordinates=NativeCoordinates([1.,np.nan,3.],[4.,np.nan,6.],x_unit='m',y_unit='m',crs='EPSG:32718'))

@pytest.mark.parametrize('modality,unit',[('Seismics','ms'),('GPR','ns'),('Airborne radar','ns')])
def test_crop_preserves_time_samples_mask_and_navigation(modality,unit,tmp_path):
 p=profile(modality,unit);before=p.amplitudes.copy();r=crop_profile(p,.25,.75,cache_directory=tmp_path)
 assert (r.start_index,r.stop_index)==(2,7) and r.actual_start==.25 and r.actual_end==.75
 q=r.profile;assert q.shape==(5,3);np.testing.assert_array_equal(q.amplitudes,p.amplitudes[2:7]);np.testing.assert_array_equal(q.valid_mask,p.valid_mask[2:7]);np.testing.assert_array_equal(q.record_ids,p.record_ids)
 np.testing.assert_array_equal(q.sample_axes[0].values,p.sample_axes[0].values[2:7]);assert q.sample_axes[0].reference=='instrument start';assert q.coordinates is p.coordinates
 np.testing.assert_array_equal(p.amplitudes,before);assert not q.amplitudes.flags.writeable


def test_processed_crop_uses_evaluated_support_and_preserves_source():
 p=profile();processed=p.amplitudes.astype(float)*2;processed[4,0]=np.nan
 r=crop_profile(p,.25,.75,data=processed)
 assert not r.profile.valid_mask[2,0] and r.profile.valid_mask[1,1]
 assert r.profile.amplitudes[0,0]==p.amplitudes[2,0]*2
 assert not p.valid_mask[3,1] and p.amplitudes[4,0]!=processed[4,0]


def test_remap_preserves_supported_picks_and_counts_omissions():
 p=profile();cat=PickingCatalog(p).edit(1,[(p.key_at(0),Pick.for_profile(p,.25,Provenance.SMART)),(p.key_at(1),Pick.for_profile(p,.125)),(p.key_at(2),Pick.for_profile(p,.75))])
 cat=cat.properties(1,name='Bottom',color='#123456',visible=False,locked=True)
 r=crop_profile(p,.25,.75)
 out=Profile(source=SourceIdentity('b'*64,'segy:section'),modality=p.modality,
   amplitudes=r.profile.amplitudes,valid_mask=r.profile.valid_mask,record_ids=r.profile.record_ids,
   amplitude_unit=p.amplitude_unit,sample_axes=r.profile.sample_axes,trace_axes=p.trace_axes,coordinates=p.coordinates)
 mapped,omitted=remap_catalog(cat,r,out)
 assert omitted==1 and len(mapped.get(1).picks)==2
 assert mapped.get(1).name=='Bottom' and mapped.get(1).color=='#123456' and mapped.get(1).locked and not mapped.get(1).visible
 assert mapped.get(1).picks[out.key_at(0)].provenance is Provenance.SMART


def test_inclusive_limits_rounding_and_validation():
 p=profile(unit='us',times=np.arange(8)*.025+.975)
 r=crop_profile(p,1.0250000000000001,1.1000000000000001)
 assert r.start_index==2 and r.stop_index==6
 for a,b in [(0,1),(.5,.5),(float('nan'),1),(1.01,1.011)]:
  with pytest.raises(ValueError):crop_profile(p,a,b)
 with pytest.raises(ValueError,match='budget'):crop_profile(profile(),.125,.5,budget=10)
 token=CancellationToken();token.cancel()
 with pytest.raises(Cancelled):crop_profile(profile(),.125,.5,token=token)
 # A real offset must not be snapped into the selected window.
 q=crop_profile(profile(),.25+1e-10,.75-1e-10)
 assert (q.start_index,q.stop_index)==(3,6)


def test_remap_accepts_equivalent_time_units():
 p=profile(unit='us',times=np.arange(8)*.025+1.)
 # Seismic picks are in ms, so 1.05 us corresponds to .00105 ms.
 cat=PickingCatalog(p).edit(1,[(p.key_at(0),Pick.for_profile(p,.00105))])
 r=crop_profile(p,1.025,1.125)
 q=Profile(source=SourceIdentity('b'*64,'segy:section'),modality=p.modality,
   amplitudes=r.profile.amplitudes,valid_mask=r.profile.valid_mask,record_ids=p.record_ids,
   amplitude_unit=p.amplitude_unit,sample_axes=[Axis('two_way_time',r.profile.sample_axes[0].values*.001,'ms')])
 mapped,omitted=remap_catalog(cat,r,q)
 assert omitted==0 and mapped.get(1).picks[q.key_at(0)].value==pytest.approx(.00105)


def test_variable_delay_rejected():
 t=np.arange(8)*1.
 p=Profile(source=SourceIdentity('a'*64,'segy:section'),modality='Seismics',amplitudes=np.zeros((8,2)),
   valid_mask=np.ones((8,2),bool),record_ids=np.arange(2),amplitude_unit='counts',
   sample_axes=[Axis('two_way_time',t,'ms')],segy_delays_ms=(0,0),segy_native_samples=8)
 with pytest.raises(ValueError,match='Variable-delay'):crop_profile(p,0.,4.)


def test_real_segy_crops_at_400ms_without_source_mutation(tmp_path):
 path=os.getenv('ECHODZPRO_BALANCE_SGY')
 if not path:pytest.skip('Real SEG-Y not configured')
 from echodzpro.readers.rsd_project import import_recording
 path=Path(path)
 def digest():
  with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
 before=digest();p=import_recording(path,cache_directory=tmp_path).project.entries[0].profile
 r=crop_profile(p,0.,400.,cache_directory=tmp_path)
 assert r.profile.shape==(3201,p.shape[1]) and r.actual_end==400.
 np.testing.assert_array_equal(r.profile.amplitudes[:,0],p.amplitudes[:3201,0]);assert digest()==before


def test_real_gpr_preserves_axis_and_source(tmp_path):
 path=os.getenv('ECHODZPRO_EQUI_GPR')
 if not path:pytest.skip('Real GPR not configured')
 from echodzpro.readers.gpr_txt import read_gpr_txt
 path=Path(path)
 def digest():
  with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
 before=digest();p=read_gpr_txt(path,samples=1024,dt_ns=12.5,gps_crs='EPSG:4326').profile
 r=crop_profile(p,0.,10000.,cache_directory=tmp_path)
 assert r.profile.shape==(801,p.shape[1]) and r.actual_end==10000.
 np.testing.assert_array_equal(r.profile.amplitudes[:,0],p.amplitudes[:801,0]);assert digest()==before
