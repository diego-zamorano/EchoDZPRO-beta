import hashlib, os, numpy as np
from pathlib import Path
from echodzpro.readers.rsd_project import import_recording
from echodzpro.picking.files import load_picking
from echodzpro.picking.unified import radar_smart
source=Path(os.environ['ECHODZPRO_GPR_TXT'])
ref=source.with_name(source.stem+'_P1.epick')
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
before=[digest(p) for p in (source,ref)]
p=import_recording(source,dat_options={'samples':1024,'dt_ns':12.5}).project.entries[0].profile
manual=load_picking(p,ref).project(1)[0]; rows=np.flatnonzero(np.isfinite(manual)); print('manual_count',len(rows),'range',rows[0],rows[-1])
for a,b in ((0,250),(188,438),(375,625)):
 for count in (2,3):
  idx=rows[np.linspace(a,b,count).astype(int)];anchors=[(int(j),int(round(manual[j]/12.5))) for j in idx]
  result=radar_smart(p,anchors); expected=np.array([manual[p.position_of(k)] for k,v in result]); values=np.array([v.value if v is not None else np.nan for k,v in result]);valid=np.isfinite(values)&np.isfinite(expected); errors=np.abs(values[valid]-expected[valid]); dif=np.abs(np.diff(values));dif=dif[np.isfinite(dif)]
  print('range',int(idx[0]),int(idx[-1]),'anchors',count,'coverage',int(valid.sum()),'of',int(np.isfinite(expected).sum()),'median_ns',round(float(np.median(errors)),2),'p90_ns',round(float(np.quantile(errors,.9)),2),'max_ns',round(float(np.max(errors)),2),'max_adjacent_ns',round(float(np.max(dif)),2),flush=True)
print('sha256',before,'unchanged',[digest(q)==v for q,v in zip((source,ref),before)])
