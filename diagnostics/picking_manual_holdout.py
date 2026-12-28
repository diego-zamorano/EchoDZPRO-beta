import os,hashlib,numpy as np
from pathlib import Path
from echodzpro.readers.rsd_project import import_recording
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.picking.files import load_picking
from echodzpro.picking.unified import radar_smart,reflector_segment,SeismicDetection
from echodzpro.processing import Stack

def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def report(tag,p,cat,spans,calc,dt):
 values,prov,_=cat.project(1);rows=np.flatnonzero(np.isfinite(values)); print(tag,'manual',sum(x=='manual' for x in prov),'interpolated',sum(x=='interpolated' for x in prov),flush=True)
 for lo,hi in spans:
  for count in (2,3):
   ids=np.linspace(lo,hi,count,dtype=int);anchors=[(int(j),int(round(values[j]/dt))) for j in ids];result=calc(p,anchors)
   j=np.array([p.position_of(k) for k,_ in result]);v=np.array([q.value if q else np.nan for _,q in result]); m=np.array([prov[t]=='manual' for t in j]) & ~np.isin(j,ids) & np.isfinite(v) & np.isfinite(values[j]);error=np.abs(v[m]-values[j[m]])
   print(tag,'span',lo,hi,'anchors',count,'manual_holdout_n',len(error),'median',float(np.median(error)) if len(error) else None,'p90',float(np.quantile(error,.9)) if len(error) else None,'max',float(np.max(error)) if len(error) else None,flush=True)
g=Path(os.environ['ECHODZPRO_GPR_TXT']); gr=g.with_name(g.stem+'_P1.epick');s=Path(os.environ['ECHODZPRO_SMART_MANUAL_TXT']); sr=Path(os.environ['ECHODZPRO_SMART_MANUAL_EPICK']); files=[g,gr,s,sr]; before=[sha(x) for x in files]
p=import_recording(g,dat_options={'samples':1024,'dt_ns':12.5}).project.entries[0].profile;c=load_picking(p,gr);report('GPR_ns',p,c,[(337,587),(525,775),(712,962)],radar_smart,12.5)
p=read_bubbles_txt(s).profile;c=load_picking(p,sr);stack=Stack().add('FFT Band-pass',(100,700,20));cfg=SeismicDetection(polarity='Reflector',contrast=.30,corridor_ms=5.);report('Seismic_ms',p,c,[(0,2000),(2000,4000),(4000,6495)],lambda p,a:reflector_segment(p,a,cfg,stack),.125)
print('sha_unchanged', [sha(x) for x in files]==before,flush=True)
