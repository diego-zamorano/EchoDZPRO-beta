"""Small deterministic demonstrations independent of open profiles and layers."""
import numpy as np
from . import filters1d, gains, migration, radar_filters as radar, spatial, sonar_filters
from .processing import Operation as Op, PARAMS
from .horizon_layers import Frozen, MUTES
from .trace_qc import QC, Selection

CHOICES = tuple(op for op in Op if op not in (Op.EXCLUDE, Op.AIRBORNE_MIGRATION)) + QC
EXTRA = {
    Op.GAIN:(("Value",), (2.,)), Op.OFFSET:(("Value",), (.4,)),
    Op.TOP:(("Destination bottom horizon","Transition","Transition width (ms)"),(1,"exponential",5.)),
    Op.ABOVE:(("Cosine taper (ms)",),(2.,)), Op.BELOW:(("Cosine taper (ms)",),(2.,)),
    Op.BETWEEN:(("Lower horizon","Cosine taper (ms)"),(2,2.)),
    Op.BAND:(("Half-width (ms)","Cosine taper (ms)"),(2.,1.)),
    "Weak RMS":(("Maximum RMS",),(.02,)), "High RMS":(("Minimum RMS",),(.2,)),
    "Clipping":(("Absolute clipping threshold",),(2.,)),
    "Similar waveform":(("Trace position (0-based)","Minimum signed correlation"),(12,.9)),
    "Exclude record":(("Trace position (0-based)",),(12,))
}


def settings(op):
    if op == Op.REFERENCED_DISTANCE:
        return ('Variation (dB/100 m)',),(-3.,)
    if op == Op.SEG_DIFFERENCE:
        return ("Maximum GPS gap (m)",),(50.,)
    if op in spatial.SEG_PARAMS:
        return ("Window (traces)","Maximum GPS gap (m)"),(5.,50.)
    if op in sonar_filters.PARAMS:
        return PARAMS[op], (3.,)
    if op in EXTRA:
        return EXTRA[op]
    if op in migration.GPR_OPERATIONS:
        return PARAMS[op], (.168, 0., 0., 8., 3., .8, 0) + ((0., 0) if op == Op.GPR_KIRCHHOFF else ())
    if op in migration.SIGNED_OPERATIONS:
        return migration.FIELDS, (1500.,12.,4.,0,0.,0.,0,1.)
    if op in migration.PARAMS:
        return PARAMS[op], (1500.,12.,4.,0,0.,0.,0,1.)
    module = next(m for m in (radar,filters1d,gains,spatial) if op in m.PARAMS)
    return PARAMS[op],module.defaults(op,80e6 if module is radar else 8000.,1024)


def signal(op,fs):
    n = 1024
    t = np.arange(n)[:,None]
    x = np.arange(25)[None,:]
    rng = np.random.default_rng(507)
    def pulse(c,w):
        u = ((t-c)/w)**2
        return (1-2*u)*np.exp(-u)
    if op in migration.GPR_OPERATIONS:
        return pulse(np.hypot(1000., 2*.8*(x-12)/.168)*(fs/1e9), 4)
    if op in migration.PARAMS:
        return pulse(np.hypot(.009,2*(x-12)/1500)*fs,4)
    a = .6*pulse(160+1.5*x,10)+.32*pulse(530+.55*(x-12)**2,7)+.13*pulse(850-x,6)
    a += .4*pulse(340,5) + rng.normal(size=a.shape)*.018
    if op in spatial.PARAMS or op in spatial.SEG_PARAMS or op in QC or op in radar.GRID or op in radar.QC:
        a[:,4]*=4
        a[:,8]*=.025
        a[470:610,12]=0
        a[160,16]=3.
        if op==Op.RADAR_PARTIAL:
            a[760:,19]=np.nan
    elif op not in MUTES:
        f = (1e6,10e6,31e6) if op in radar.PARAMS else (50,370,1700)
        a += .12+.08*np.sin(t*.017)+sum(.08*np.sin(t*2*np.pi*hz/fs) for hz in f)
        a[400,12]=1.5
        if op==Op.NORMALIZE:
            a*=1500
    return a


def example(op,values=None,fs=None):
    op = op if op in QC else Op(op)
    fs = fs or (80e6 if op in radar.PARAMS or op in migration.GPR_OPERATIONS else 8000.)
    p = tuple(values if values is not None else settings(op)[1])
    if op is Op.REFERENCED_DISTANCE:p=(*p,4326)
    a = signal(op,fs)
    n,m = a.shape
    records = np.arange(1,m+1)
    if op in sonar_filters.PARAMS:
        b = sonar_filters.apply(op,p,a)
    elif op in radar.PARAMS:
        distance = None
        if op is Op.RADAR_SHARED_DISTANCE:
            p = (p[0], 0)
            distance = np.arange(a.shape[1], dtype=float) * 12.5
        b = radar.apply(op,p,fs,a,records=records,partial=~np.isfinite(a).all(axis=0),distance=distance)
    elif op in filters1d.PARAMS:
        b = filters1d.apply(op,p,fs,a)
    elif op in gains.PARAMS:
        b = gains.apply(op,p,fs,a,distance=np.linspace(0,200,m),time_ms=np.arange(n)*1000/fs)
    elif op in spatial.SEG_PARAMS:
        # Illustrative track: 10 m steps and a visible 100 m GPS gap.
        gap=float(p[0] if op == Op.SEG_DIFFERENCE else p[1]); segments=np.ones(m,dtype=int)
        if gap < 100:segments[13:]=2
        params=(gap,4326) if op == Op.SEG_DIFFERENCE else (p[0],gap,4326)
        b=spatial.apply(op,params,fs,a.copy(),records=records,segments=segments)
    elif op in spatial.PARAMS:
        b = spatial.apply(op,p,fs,a.copy(),records=records)
    elif op in migration.GPR_OPERATIONS:
        from .domain import Profile, SourceIdentity, Axis
        profile = Profile(source=SourceIdentity("a"*64, "gpr:txt"), modality="GPR",
                          amplitudes=a, record_ids=records, amplitude_unit="count",
                          sample_axes=[Axis("two_way_time", np.arange(n)*(1e9/fs), "ns")],
                          trace_axes=[Axis("distance", .8 * np.arange(m), "m")])
        b = migration.gpr_migration(a, profile, p, method='kirchhoff' if op == Op.GPR_KIRCHHOFF else 'stack')
    elif op in migration.PARAMS:
        v,ap,gap,model,offset,angle,aa,dx = p
        if (not model and offset) or gap<=0 or dx<0 or not np.isfinite(p).all():
            raise ValueError("Check spacing and gap. Zero-offset models require zero offset.")
        x = np.arange(m)*(dx or 1.)
        if not dx:x[18:] += 2.
        segments = np.cumsum(np.r_[True,np.diff(x)>gap])
        signed=op in migration.SIGNED_OPERATIONS
        b = migration.migrate(a,1/fs,x,segments,velocity=v,aperture=ap,
            method=migration.METHODS[op],
            model=("zero","absolute","relative")[int(model)],offset=offset,angle=angle or None,antialias=bool(aa),
            origin=-10/fs if signed else 0,allow_negative_origin=signed)
    elif op in MUTES:
        ids = (1,2) if op==Op.BETWEEN else (1,)
        def row(j):
            top = 20+.18*j
            if op==Op.TOP and p[0]!=1:top=68.
            return (j,top,(68. if p[0]==2 else 98.)+.04*(j-12)**2) if len(ids)==2 else (j,top)
        ref = Frozen("a"*64,"bubbles:txt",n,0.,1000/fs,ids,tuple(row(int(j)) for j in records),
                     float(p[-1]),float(p[0]) if op==Op.BAND else 0.,p[1] if op==Op.TOP else "cosine")
        b = ref.apply(op,a.copy(),records)
    elif op in QC:
        from .domain import Profile,SourceIdentity,Axis
        profile = Profile(source=SourceIdentity("a"*64,"bubbles:txt"),modality="Seismics",amplitudes=a,
                          record_ids=records,amplitude_unit="count",
                          sample_axes=[Axis("two_way_time",np.arange(n)*1000/fs,"ms")])
        j = int(p[0]) if op in ("Similar waveform","Exclude record") else None
        if j is not None and not 0<=j<m:raise ValueError("Example trace positions run from 0 to 24.")
        chosen = Selection.select(profile,op,0. if op=="Exclude record" else p[-1],j)
        b = a.copy()
        b[:,np.isin(records,chosen.records)]=np.nan
    elif op==Op.GAIN:b=a*p[0]
    elif op==Op.OFFSET:b=a+p[0]
    else:raise ValueError("Select an exclusion criterion.")
    return a,b,fs
