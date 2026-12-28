import os,hashlib,time,numpy as np
from pathlib import Path
from echodzpro.picking.files import load_picking
from echodzpro.picking.unified import reflector_segment
from echodzpro.processing import Stack
from echodzpro.picking.unified import SeismicDetection
from echodzpro.readers.bubbles_txt import read_bubbles_txt
p=Path(os.environ['ECHODZPRO_SMART_MANUAL_TXT']); f=Path(os.environ['ECHODZPRO_SMART_MANUAL_EPICK'])
def sha(p):
 with p.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
before=[sha(p),sha(f)]; profile=read_bubbles_txt(p).profile; truth=load_picking(profile,f).project(1)[0]; stack=Stack().add('FFT Band-pass',(100,700,20));cfg=SeismicDetection(polarity='Reflector',contrast=.30,corridor_ms=5.)
for lo,hi in ((0,2000),(2000,4000),(4000,6495)):
 for n in (2,3):
  ids=np.linspace(lo,hi,n,dtype=int);anchors=[(int(j),int(round(truth[j]/.125))) for j in ids];t=time.perf_counter(); out=reflector_segment(profile,anchors,cfg,stack)
  values=np.array([q.value if q is not None else np.nan for _,q in out]); expected=truth[lo:hi+1];valid=np.isfinite(expected)&np.isfinite(values); error=np.abs(values[valid]-expected[valid]);d=np.diff(values);d=d[np.isfinite(d)]
  print('span',lo,hi,'anchors',n,'nvalid',int(valid.sum()),'total',len(expected),'median',float(np.median(error)),'p90',float(np.quantile(error,.9)),'max',float(np.max(error)),'max_step',float(np.max(np.abs(d))),'sec',round(time.perf_counter()-t,2),flush=True)
print('sha_unchanged',[sha(p),sha(f)]==before,flush=True)

