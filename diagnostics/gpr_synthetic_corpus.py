"""Diagnostic corpus with synthetic, known reflector positions; no pass threshold."""
import json
import numpy as np
from echodzpro.domain import Profile, SourceIdentity, Axis
from echodzpro.picking.unified import radar_smart


def case(name):
    rng=np.random.default_rng(20261216)
    ns,nt=160,121
    j=np.arange(nt); z=np.arange(ns)[:,None]
    truth=48+np.rint(12*np.sin(np.pi*j/120)).astype(int)
    if name=='crossing':
        other=truth+np.rint((j-60)*.45).astype(int)
    else:
        other=truth+14
    def pulse(center):
        q=(z-center[None,:])/2.0
        return (1-2*q*q)*np.exp(-q*q)
    data=pulse(truth)+(.85 if name=='crossing' else 1.2)*pulse(other)+rng.normal(0,.05,(ns,nt))
    if name=='phase_reversal': data[:,61:]*=-1
    valid=np.ones((ns,nt),bool)
    if name=='gap':valid[:,55:61]=False
    profile=Profile(source=SourceIdentity('a'*64,'gpr:txt'),modality='GPR',amplitudes=data,
        record_ids=j,amplitude_unit='synthetic',valid_mask=valid,
        sample_axes=[Axis('two_way_time',np.arange(ns,dtype=float),'ns')])
    return profile,truth


def main():
    for name in ('parallel','crossing','phase_reversal','gap'):
        p,truth=case(name)
        for idx in ((0,120),(0,30,90,120)):
            anchors=[(int(j),int(truth[j])) for j in idx]
            result=radar_smart(p,anchors)
            positions=np.array([p.position_of(key) for key,_ in result])
            values=np.array([pick.value if pick is not None else np.nan for _,pick in result])
            valid=np.isfinite(values);e=np.abs(values[valid]-truth[positions[valid]])
            dif=np.abs(np.diff(values));dif=dif[np.isfinite(dif)]
            print(json.dumps(dict(case=name,anchors=idx,coverage=int(valid.sum()),total=len(values),
                median_samples=float(np.median(e)) if e.size else None,
                p90_samples=float(np.percentile(e,90)) if e.size else None,
                max_samples=float(e.max()) if e.size else None,
                max_step=float(dif.max()) if dif.size else None)))
if __name__=='__main__':main()
