"""Immutable, ordered pointwise processing recipes; original is never editable.

Pointwise layers and trace-local seismic filters. Time filters require full traces.
"""
from dataclasses import dataclass, replace
from enum import StrEnum
from numbers import Real
import math
import numpy as np
from . import filters1d, gains, spatial, migration, radar_filters, sonar_filters
from .horizon_layers import Frozen, MUTES
from .trace_qc import Selection
from .airborne_recipe import AirborneMigration

PARAMS = {**radar_filters.PARAMS, **filters1d.PARAMS, **gains.PARAMS, **spatial.PARAMS, **spatial.SEG_PARAMS, **migration.PARAMS, **sonar_filters.PARAMS}

class Operation(StrEnum):
    SONAR_MEAN = sonar_filters.MEAN
    SONAR_MEDIAN = sonar_filters.MEDIAN
    RADAR_DC = radar_filters.DC
    RADAR_DEWOW = radar_filters.DEWOW
    RADAR_BAND = radar_filters.BAND
    RADAR_BUTTER = radar_filters.BUTTER
    RADAR_AGC = radar_filters.AGC
    RADAR_LINEAR = radar_filters.LINEAR
    RADAR_EXP = radar_filters.EXP
    RADAR_MANUAL = radar_filters.MANUAL
    RADAR_BACKGROUND = radar_filters.BACKGROUND
    RADAR_MIX = radar_filters.MIX
    RADAR_MEDIAN = radar_filters.MEDIAN
    RADAR_WEAK = radar_filters.WEAK
    RADAR_PARTIAL = radar_filters.PARTIAL
    RADAR_SPIKE = radar_filters.SPIKE
    RADAR_PREDICT = radar_filters.PREDICT
    RADAR_ENERGY_DECAY = radar_filters.ENERGY_DECAY
    RADAR_SHARED_AGC = radar_filters.SHARED_AGC
    RADAR_SHARED_GAIN = radar_filters.SHARED_GAIN
    RADAR_SHARED_NORMALIZE = radar_filters.SHARED_NORMALIZE
    RADAR_SHARED_DISTANCE = radar_filters.SHARED_DISTANCE
    RADAR_SHARED_STRIPE = "Radar shared Stripe compensation"
    RADAR_SHARED_RUNNING = "Radar shared Running mean X"
    RADAR_SHARED_SUBTRACT = "Radar shared Subtract running mean X"
    RADAR_SHARED_STACK = "Radar shared Stack local"
    RADAR_SHARED_BACKGROUND = "Radar shared Remove background"
    RADAR_SHARED_DIFFERENCE = "Radar shared Trace difference"
    RADAR_SHARED_AVG = "Radar shared Average XY"
    RADAR_SHARED_MED = "Radar shared Median XY"
    RADAR_SHARED_DILATE = "Radar shared Dilate XY"
    RADAR_SHARED_ERODE = "Radar shared Erode XY"
    RADAR_SHARED_TAPER = "Radar shared Taper borders"
    RADAR_SHARED_DC = "Radar shared DC"
    RADAR_SHARED_DEWOW = "Radar shared Dewow"
    RADAR_SHARED_FFT_BP = "Radar shared FFT Band-pass"
    RADAR_SHARED_FFT_LP = "Radar shared FFT Low-pass"
    RADAR_SHARED_FFT_HP = "Radar shared FFT High-pass"
    RADAR_SHARED_BUTTER_BP = "Radar shared Butterworth Band-pass"
    RADAR_SHARED_BUTTER_LP = "Radar shared Butterworth Low-pass"
    RADAR_SHARED_BUTTER_HP = "Radar shared Butterworth High-pass"
    RADAR_SHARED_NOTCH = "Radar shared Notch"
    RADAR_SHARED_MEAN_TIME = "Radar shared Mean Time"
    RADAR_SHARED_MEDIAN_TIME = "Radar shared Median Time"
    RADAR_SHARED_SPIKE = "Radar shared Spiking deconvolution"
    RADAR_SHARED_PREDICT = "Radar shared Predictive deconvolution"
    KIRCHHOFF = migration.KIRCHHOFF
    DIFFRACTION = migration.STACK
    SIGNED_KIRCHHOFF = migration.SIGNED_KIRCHHOFF
    SIGNED_DIFFRACTION = migration.SIGNED_STACK
    EXPERIMENTAL = migration.EXPERIMENTAL
    GPR_MIGRATION = migration.GPR_STACK
    GPR_KIRCHHOFF = migration.GPR_KIRCHHOFF
    AIRBORNE_MIGRATION = "Airborne two-layer migration"
    STRIPE = spatial.STRIPE
    RUNNING = spatial.MEAN
    SUBTRACT = spatial.SUB
    SEG_RUNNING = spatial.SEG_MEAN
    SEG_SUBTRACT = spatial.SEG_SUB
    SEG_DIFFERENCE = spatial.SEG_DIFF
    STACK = spatial.STACK
    BACKGROUND = spatial.BACKGROUND
    DIFFERENCE = spatial.DIFF
    AVG = spatial.AVG
    MED = spatial.MED
    DILATE = spatial.DILATE
    ERODE = spatial.ERODE
    TAPER = spatial.TAPER
    RMS_MUTE = spatial.LOW_MASK
    RMS_REPAIR = spatial.LOW_REPAIR
    DROPOUT_MASK = spatial.MASK
    DROPOUT_REPAIR = spatial.REPAIR
    EXCLUDE = "Exclude traces"
    TOP = "Top Mute"
    ABOVE = "Mute Above"
    BELOW = "Mute Below"
    BETWEEN = "Mute Between"
    BAND = "Reflection Band"
    GAIN = "Gain"
    OFFSET = "Offset"
    SPIKE = filters1d.SPIKE
    PREDICT = filters1d.PREDICT
    DC = 'Remove DC'
    DEWOW = 'Dewow'
    FFT_BP = 'FFT Band-pass'
    FFT_LP = 'FFT Low-pass'
    FFT_HP = 'FFT High-pass'
    BUTTER_BP = 'Butterworth Band-pass'
    BUTTER_LP = 'Butterworth Low-pass'
    BUTTER_HP = 'Butterworth High-pass'
    NOTCH = 'Notch'
    MEAN_TIME = 'Mean Time'
    MEDIAN_TIME = 'Median Time'
    AGC = "AGC-Gain"
    EXP = "Energy decay"
    POWER = "Gain function"
    NORMALIZE = "Trace normalize"
    WINDOW_NORMALIZE = gains.WINDOW_NORMALIZE
    HORIZONTAL = "X-distance decay(db)"
    REFERENCED_DISTANCE = gains.REFERENCED_DISTANCE
    TIMED_ENERGY = gains.TIMED_ENERGY
    TIMED_FUNCTION = gains.TIMED_FUNCTION


def number(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError("Layer parameter must be a real number.")
    v = float(value)
    if not math.isfinite(v) or abs(v)>1e12:
        raise ValueError("Layer parameter must be finite and within +/-1e12.")
    return v

@dataclass(frozen=True, slots=True)
class Layer:
    id: int
    operation: Operation
    value: float | tuple[float,...] | Frozen | Selection | AirborneMigration
    visible: bool = True
    locked: bool = False
    trace_range: object = None

    def __post_init__(self):
        if type(self.id) is not int or self.id<1:
            raise ValueError("Positive layer ID required.")
        object.__setattr__(self,"operation",Operation(self.operation))
        if self.operation is Operation.AIRBORNE_MIGRATION:
            obj = AirborneMigration(**self.value) if isinstance(self.value,dict) else self.value
            if not isinstance(obj, AirborneMigration):
                raise ValueError("Frozen airborne migration geometry and surface are required.")
            object.__setattr__(self,"value",obj)
        elif self.operation is Operation.EXCLUDE:
            obj = Selection(**self.value) if isinstance(self.value,dict) else self.value
            if not isinstance(obj, Selection):
                raise ValueError("Trace selection required.")
            object.__setattr__(self,"value",obj)
        elif self.operation in MUTES:
            frozen = Frozen(**self.value) if isinstance(self.value,dict) else self.value
            if (not isinstance(frozen,Frozen) or len(frozen.ids)!=1+int(self.operation is Operation.BETWEEN)
                    or (self.operation is Operation.BAND and frozen.width<=0)):
                raise ValueError("Invalid horizon layer parameters.")
            if frozen.waiting and (self.visible or self.operation is not Operation.TOP):
                raise ValueError("Bind a destination horizon before enabling Top Mute.")
            if frozen.fixed_time is not None and self.operation not in (Operation.ABOVE,Operation.BELOW):
                raise ValueError("A fixed time is supported only for Mute Above or Below.")
            if self.operation not in (Operation.TOP,Operation.ABOVE,Operation.BELOW) and frozen.shape!="cosine":
                raise ValueError("This horizon filter requires a cosine transition.")
            if self.operation is Operation.TOP and frozen.shape=='direct':
                raise ValueError("Top Mute uses zero transition width for a direct mute.")
            object.__setattr__(self,"value",frozen)
        elif self.operation in PARAMS:
            if not isinstance(self.value,(tuple,list)) or len(self.value)!=len(PARAMS[self.operation]):
                raise ValueError("Invalid filter parameter count.")
            object.__setattr__(self,"value",tuple(number(x) for x in self.value))
        else:
            object.__setattr__(self,"value",number(self.value))
        if type(self.visible) is not bool or type(self.locked) is not bool:
            raise TypeError("Layer flags must be Boolean.")
        if self.trace_range is not None:
            from .trace_range import TraceRange
            selected=TraceRange(**self.trace_range) if isinstance(self.trace_range,dict) else self.trace_range
            if not isinstance(selected,TraceRange):raise ValueError('Invalid trace-range selection.')
            if not trace_range_supported(self.operation):raise ValueError('Trace range is not validated for this filter.')
            object.__setattr__(self,'trace_range',selected)


def trace_range_supported(operation):
    """Operations whose output range is computed with the required context."""
    op=Operation(operation)
    safe_spatial=(*spatial.PARAMS,*spatial.SEG_PARAMS)
    safe_radar_grid=(*radar_filters.SHARED_SPATIAL,radar_filters.BACKGROUND,radar_filters.MIX,radar_filters.MEDIAN)
    return op in (*filters1d.PARAMS,*gains.PARAMS,*radar_filters.SHARED_FILTERS,
                  *radar_filters.GAINS,*sonar_filters.PARAMS,*safe_spatial,*safe_radar_grid,
                  *MUTES,*migration.PARAMS,Operation.AIRBORNE_MIGRATION,
                  Operation.GAIN,Operation.OFFSET,Operation.EXCLUDE)

@dataclass(frozen=True, slots=True)
class Stack:
    layers: tuple[Layer,...] = ()
    next_id: int = 1

    def __post_init__(self):
        if not isinstance(self.layers,tuple) or len(self.layers)>128 or any(not isinstance(l,Layer) for l in self.layers):
            raise ValueError("Invalid processing stack (maximum 128 layers).")
        ids=[l.id for l in self.layers]
        if len(ids)!=len(set(ids)) or type(self.next_id) is not int or self.next_id<=max(ids,default=0):
            raise ValueError("Invalid layer IDs.")

    def get(self,id):
        if type(id) is not int or id<=0:
            raise ValueError("ORIGINAL is protected.")
        for layer in self.layers:
            if layer.id==id:
                return layer
        raise KeyError(id)

    def add(self,operation,value,*,trace_range=None):
        return Stack(self.layers+(Layer(self.next_id,operation,value,trace_range=trace_range),),self.next_id+1)

    def properties(self,id,**changes):
        l=self.get(id)
        if not set(changes)<= {"value","visible","locked","trace_range"}:
            raise ValueError("Unknown editable layer property.")
        if l.locked and ("value" in changes or "trace_range" in changes):
            raise ValueError("Unlock layer before changing its parameter.")
        return replace(self,layers=tuple(replace(l,**changes) if x.id==id else x for x in self.layers))

    def remove(self,id):
        if self.get(id).locked:
            raise ValueError("Unlock layer before deleting.")
        return replace(self,layers=tuple(l for l in self.layers if l.id!=id))

    def move(self,id,delta):
        l=self.get(id)
        if type(delta) is not int or delta not in (-1,1):
            raise ValueError("Move must be one position.")
        a=list(self.layers);i=a.index(l);j=i+delta
        if not 0<=j<len(a):
            return self
        if l.locked or a[j].locked:
            raise ValueError("Cannot move or cross a locked layer.")
        a[i],a[j]=a[j],a[i]
        return replace(self,layers=tuple(a))

    @property
    def full_trace(self):
        return any(l.visible and (l.trace_range is not None or l.operation in PARAMS or l.operation in MUTES or l.operation in (Operation.EXCLUDE, Operation.AIRBORNE_MIGRATION)) for l in self.layers)

    @property
    def spatial_grid(self):
        return any(l.visible and (l.operation in (*spatial.PARAMS,*spatial.SEG_PARAMS) or
                   (l.operation in migration.PARAMS and l.operation not in migration.GPR_OPERATIONS))
                   for l in self.layers)

    @property
    def radar_grid(self):
        return any(l.visible and (l.operation in radar_filters.GRID or l.operation in migration.GPR_OPERATIONS or l.operation is Operation.AIRBORNE_MIGRATION)
                   for l in self.layers)

    def validate_profile(self,profile):
        from .domain import Modality
        if profile.modality is Modality.AIRBORNE and self.spatial_grid and self.radar_grid:
            raise ValueError('Cannot combine segmented spatial filtering with radar grid processing.')
        if any(layer.operation in (gains.TIMED_ENERGY,gains.TIMED_FUNCTION) for layer in self.layers) and getattr(profile,'segy_delays_ms',None) is None:
            raise ValueError('Recorded SEG-Y trace timing required for this gain.')
        if getattr(profile,"segy_delays_ms",None) is not None:
            if any(layer.operation not in (*filters1d.PARAMS, Operation.OFFSET, Operation.GAIN, 'Trace normalize', 'AGC-Gain', gains.HORIZONTAL, gains.REFERENCED_DISTANCE, gains.TIMED_ENERGY, gains.TIMED_FUNCTION, spatial.SEG_MEAN, spatial.SEG_SUB, spatial.SEG_DIFF,*migration.SIGNED_OPERATIONS) for layer in self.layers):
                raise ValueError("This processing has not been validated for variable-delay SEG-Y.")
        sonar = profile.modality in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU)
        for layer in self.layers:
            if layer.trace_range is not None:
                layer.trace_range.validate_profile(profile)
            if layer.operation is Operation.AIRBORNE_MIGRATION:
                from .airborne_migration import geometry
                recipe=layer.value
                recipe.validate(profile)
                geometry(profile,recipe.surface(profile),ice_velocity=recipe.velocity,height_m=recipe.height,
                         aperture_m=recipe.aperture,max_gap_m=recipe.gap,spacing_m=recipe.spacing,
                         source_crs=f"EPSG:{recipe.epsg}" if recipe.epsg else None)
                continue
            if sonar and layer.operation not in (*sonar_filters.PARAMS, Operation.GAIN, Operation.OFFSET):
                raise ValueError("This operation requires calibrated seismic or radar samples, not sonar intensity.")
            if layer.operation in sonar_filters.PARAMS and not sonar:
                raise ValueError("Sonar smoothing requires an RSD channel.")
            if layer.operation in migration.GPR_OPERATIONS:
                migration.gpr_geometry(profile, layer.value)
                continue
            if profile.modality is Modality.AIRBORNE:
                if layer.operation not in (*radar_filters.AIRBORNE_OPERATIONS,*spatial.SEG_PARAMS):
                    raise ValueError("This operation is unavailable for airborne radar.")
            elif layer.operation in radar_filters.PARAMS:
                if profile.modality is not Modality.GPR:
                    raise ValueError("Radar filters require a GPR profile.")
            elif profile.modality is Modality.GPR and layer.operation not in (Operation.GAIN,Operation.OFFSET):
                raise ValueError("Use radar filters with MHz and ns units on GPR profiles.")
        if sum(l.operation in migration.PARAMS or l.operation is Operation.AIRBORNE_MIGRATION for l in self.layers)>1:
            raise ValueError("Use one migration per profile.")
        if self.spatial_grid:
            margin=sum(spatial.halo(l.operation,l.value) for l in self.layers if l.visible and l.operation in (spatial.PARAMS | spatial.SEG_PARAMS))
            if margin*profile.shape[0]>2000000:
                raise ValueError("Combined spatial windows exceed the block memory budget.")
        for i,l in enumerate(self.layers):
            if l.operation in spatial.DROPOUT and i!=0:
                raise ValueError("Dropout detection must be first, before any mute or processing layer.")
        for layer in self.layers:
            if layer.operation in MUTES or layer.operation is Operation.EXCLUDE:
                layer.value.validate(profile)
        if any(l.operation in sonar_filters.PARAMS for l in self.layers):
            for layer in self.layers:
                if layer.operation in sonar_filters.PARAMS:
                    sonar_filters.validate(layer.operation, layer.value, profile.shape[0])
        if any(l.operation in PARAMS and l.operation not in sonar_filters.PARAMS for l in self.layers):
            fs=filters1d.sample_rate(profile)
            for l in self.layers:
                if l.operation in radar_filters.PARAMS:radar_filters.validate(l.operation,l.value,fs,profile.shape[0])
                elif l.operation in filters1d.PARAMS:filters1d.validate(l.operation,l.value,fs,profile.shape[0])
                elif l.operation in migration.PARAMS and l.operation not in migration.GPR_OPERATIONS:
                    migration.geometry(profile,l.value,signed=l.operation in migration.SIGNED_OPERATIONS)
                    if l.operation == migration.EXPERIMENTAL and any(l.value[3:7]):
                        raise ValueError("Experimental sum needs zero offset, fixed aperture and no anti-alias.")
                elif l.operation in (*spatial.PARAMS,*spatial.SEG_PARAMS):
                    spatial.validate(l.operation,l.value,fs,profile.shape[0])
                    if l.operation in (spatial.SEG_MEAN,spatial.SEG_SUB,spatial.SEG_DIFF):
                        if profile.modality is Modality.AIRBORNE:
                            if profile.trace_headers is None or profile.segy_delays_ms is not None:
                                raise ValueError('Airborne spatial filtering requires ReflexW trace headers.')
                            from .readers.radar_reflex import trace_geometry
                            headers=np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154)
                            delays=trace_geometry(headers)['delay_ns']
                            if not np.isfinite(delays).all() or np.any(delays != 0):
                                raise ValueError('Airborne spatial filtering requires zero per-trace delays in the ReflexW headers.')
                        elif getattr(profile,'segy_delays_ms',None) is None:
                            raise ValueError('Segmented operation requires variable-delay SEG-Y.')
                        spatial.navigation_segments(profile,l.value[0] if l.operation==spatial.SEG_DIFF else l.value[1],f'EPSG:{int(l.value[1] if l.operation==spatial.SEG_DIFF else l.value[2])}')
                elif l.operation in gains.PARAMS:
                    native=profile.segy_native_samples if l.operation=='AGC-Gain' and getattr(profile,'segy_delays_ms',None) is not None else profile.shape[0]
                    gains.validate(l.operation,l.value,fs,native)
                    if l.operation is Operation.WINDOW_NORMALIZE:
                        from .domain import AxisKind
                        axis=next((a for a in profile.sample_axes if a.kind==AxisKind.TWO_WAY_TIME),None)
                        if axis is None or axis.unit not in ('s','ms','us','ns'):
                            raise ValueError('A calibrated time axis is required for window normalization.')
                        times=axis.values*{'s':1000.,'ms':1.,'us':.001,'ns':.000001}[axis.unit]
                        if not np.any((times>=l.value[0])&(times<=l.value[1])):
                            raise ValueError('The time window does not contain any recorded samples.')
            self.distance(profile)

    def distance(self,profile):
        seismic_codes={int(l.value[1]) for l in self.layers if l.visible and l.operation is Operation.REFERENCED_DISTANCE}
        if seismic_codes:
            from .domain import Modality
            if profile.modality is not Modality.SEISMICS:raise ValueError('Seismic distance gain requires a seismic profile.')
            if len(seismic_codes)>1 or any(l.visible and l.operation==gains.HORIZONTAL for l in self.layers):raise ValueError('Use one distance reference per processing stack.')
            return gains.profile_distance(profile,f'EPSG:{seismic_codes.pop()}')
        codes = {l.value[1] for l in self.layers if l.visible and l.operation is Operation.RADAR_SHARED_DISTANCE}
        if codes:
            if len(codes) > 1:
                raise ValueError("Use one distance CRS per profile processing stack.")
            return radar_filters.distance(profile, codes.pop())
        return gains.profile_distance(profile) if any(l.visible and l.operation==gains.HORIZONTAL for l in self.layers) else None

    def paste(self,source,*,destination=None,bottom_id=None):
        """Append portable recipes with fresh IDs; no source data copied."""
        if not isinstance(source,Stack):raise TypeError("Expected Stack.")
        if any(l.trace_range is not None for l in source.layers):
            raise ValueError('Trace-range layers are source-specific and cannot be pasted.')
        if any((l.operation in MUTES and l.operation is not Operation.TOP)
               or l.operation in (Operation.EXCLUDE, Operation.AIRBORNE_MIGRATION) or l.operation in migration.PARAMS for l in source.layers):
            raise ValueError("Frozen layers are source-specific and cannot be pasted.")
        def copy_layer(layer,i):
            if layer.operation is not Operation.TOP:
                return replace(layer,id=self.next_id+i)
            if destination is None or bottom_id is None:
                raise ValueError("Choose the destination bottom horizon.")
            value=Frozen.capture(destination,[bottom_id],layer.value.taper,
                                 shape=layer.value.shape,allow_empty=True)
            return replace(layer,id=self.next_id+i,value=value,
                           visible=layer.visible and not value.waiting)
        rows=tuple(copy_layer(l,i) for i,l in enumerate(source.layers))
        return Stack(self.layers+rows,self.next_id+len(rows))

    def evaluate(self,data,valid=None,*,fs=None,distance=None,records=None,offset=0,total=None,backgrounds=None,protected=None,check=None,progress=None,profile=None,segments=None):
        """Derived float64 copy, NaN for invalid/overflow; never fill missing data."""
        a=np.array(data,dtype=np.float64,copy=True)
        if valid is not None:
            v=np.asarray(valid)
            if v.shape!=a.shape or v.dtype.kind!="b":
                raise ValueError("Invalid mask.")
            a[~v]=np.nan
        a[~np.isfinite(a)]=np.nan
        partial = ~np.isfinite(a).all(axis=0) if any(l.operation==radar_filters.PARTIAL for l in self.layers) else None
        if distance is None and profile is not None:
            distance = self.distance(profile)
        if self.radar_grid and (offset or (total is not None and total!=a.shape[1])):
            raise ValueError("Radar neighbourhood filters require the original full grid.")
        with np.errstate(over="ignore",invalid="ignore"):
            for number,l in enumerate(self.layers):
                if check:
                    check()
                if l.visible:
                    if l.trace_range is not None:
                        l.trace_range.validate_source(profile)
                        selected=l.trace_range.mask(records,a.shape[1])
                        # Save only columns outside the target; calculations use
                        # the same complete input context as the full filter.
                        outside=~selected
                        unchanged=a[:,outside].copy()
                    if l.operation in radar_filters.PARAMS:
                        callback = (lambda i,n:progress(number+i/n,len(self.layers))) if progress else None
                        a=radar_filters.apply(l.operation,l.value,fs,a,records=records,
                                              partial=partial,check=check,progress=callback,distance=distance)
                    elif l.operation in sonar_filters.PARAMS:
                        a=sonar_filters.apply(l.operation,l.value,a,check=check)
                    elif l.operation is Operation.EXCLUDE:
                        l.value.apply(a,records)
                    elif l.operation in MUTES:
                        a=l.value.apply(l.operation,a,records)
                    elif l.operation is Operation.GAIN:
                        a*=l.value
                    elif l.operation is Operation.OFFSET:
                        a+=l.value
                    elif l.operation is Operation.AIRBORNE_MIGRATION:
                        if profile is None or a.shape != profile.shape:
                            raise ValueError("Airborne migration requires the complete native profile grid.")
                        from .airborne_migration import airborne_migration
                        recipe=l.value
                        callback = (lambda fraction: progress(number + fraction, len(self.layers))) if progress else None
                        a=airborne_migration(profile,a,recipe.surface(profile),ice_velocity=recipe.velocity,
                            height_m=recipe.height,aperture_m=recipe.aperture,max_gap_m=recipe.gap,
                            spacing_m=recipe.spacing,source_crs=f"EPSG:{recipe.epsg}" if recipe.epsg else None,
                            check=check,progress=callback)
                    elif l.operation in migration.GPR_OPERATIONS:
                        if profile is None or a.shape != profile.shape:
                            raise ValueError("GPR migration requires the complete native profile grid.")
                        callback = (lambda fraction: progress(number + fraction, len(self.layers))) if progress else None
                        a = migration.gpr_migration(a, profile, l.value,
                            method="kirchhoff" if l.operation is Operation.GPR_KIRCHHOFF else "stack",
                            check=check, progress=callback)
                    elif l.operation in migration.PARAMS:
                        raise ValueError("Migration needs the metric profile grid.")
                    elif l.operation is Operation.RMS_MUTE:
                        from .dropout import detect
                        floor=None if backgrounds is None else backgrounds.get(l.id)
                        spatial.validate(l.operation,l.value,fs,len(a))
                        a,detected,_=detect(a,fs,l.value,records,floor)
                        # Detection uses neighbouring traces as context, but
                        # protection belongs only to selected output columns.
                        if l.trace_range is not None:detected &= selected[None,:]
                        protected=detected if protected is None else (protected | detected)
                        a=a.astype(np.float32).astype(float)
                    elif l.operation in (*spatial.PARAMS,*spatial.SEG_PARAMS):
                        part=None if segments is None else segments.get(l.id)
                        if l.operation in (spatial.SEG_MEAN,spatial.SEG_SUB,spatial.SEG_DIFF) and part is None:
                            if profile is None:raise ValueError('Explicit profile and navigation segments required.')
                            gap,code=(l.value[0],l.value[1]) if l.operation==spatial.SEG_DIFF else (l.value[1],l.value[2])
                            part=spatial.navigation_segments(profile,gap,f'EPSG:{int(code)}')[offset:offset+a.shape[1]]
                        a=spatial.apply(l.operation,l.value,fs,a,offset=offset,total=total,records=records,
                                        background=None if backgrounds is None else backgrounds.get(l.id),segments=part,check=check)
                    elif l.operation in gains.PARAMS:
                        time_ms=None
                        if l.operation in (gains.TIMED_ENERGY,gains.TIMED_FUNCTION,gains.WINDOW_NORMALIZE):
                            from .domain import AxisKind
                            if profile is None or a.shape[0]!=profile.shape[0] or (l.operation!=gains.WINDOW_NORMALIZE and profile.segy_delays_ms is None):
                                raise ValueError('Recorded SEG-Y time axis required for this gain.')
                            axis=next(axis for axis in profile.sample_axes if axis.kind==AxisKind.TWO_WAY_TIME)
                            time_ms=axis.values*{'s':1000.,'ms':1.,'us':.001,'ns':.000001}[axis.unit]
                        a=gains.apply(l.operation,l.value,fs,a,distance=distance,time_ms=time_ms)
                    else:
                        a=filters1d.apply(l.operation,l.value,fs,a)
                    a[~np.isfinite(a)]=np.nan
                    if protected is not None:a[protected & np.isfinite(a)]=0.
                    if l.trace_range is not None:
                        # Some operators return Float32; restore unselected
                        # Float64 input only after promoting the result.
                        if a.dtype!=np.float64:a=a.astype(np.float64)
                        a[:,outside]=unchanged
        return a

    def dump(self):
        return {"next_id":self.next_id,"layers":[{"id":l.id,"operation":str(l.operation),
                "value":l.value.dump() if isinstance(l.value,(Frozen,Selection,AirborneMigration)) else list(l.value) if isinstance(l.value,tuple) else l.value,"visible":l.visible,"locked":l.locked,
                **({'trace_range':l.trace_range.dump()} if l.trace_range is not None else {})} for l in self.layers]}

    @classmethod
    def load(cls,obj):
        if not isinstance(obj,dict) or set(obj)!={"next_id","layers"} or not isinstance(obj["layers"],list) or len(obj["layers"])>128:
            raise ValueError("Invalid processing manifest.")
        rows=[]
        for row in obj["layers"]:
            if not isinstance(row,dict) or set(row) not in ({"id","operation","value","visible","locked"},{"id","operation","value","visible","locked","trace_range"}):
                raise ValueError("Invalid layer record.")
            rows.append(Layer(**row))
        return cls(tuple(rows),obj["next_id"])

class LayerHistory:
    """Bounded recipe-only history. Separate from picking commands."""
    def __init__(self,stack=None,max_commands=100):
        if type(max_commands) is not int or not 0<=max_commands<=1000:
            raise ValueError("Invalid processing history limit.")
        self._current=Stack() if stack is None else stack
        if not isinstance(self._current,Stack):
            raise TypeError("Expected Stack.")
        self._limit=max_commands
        self._undo=[];self._redo=[];self._busy=False
    @property
    def current(self): return self._current
    @property
    def can_undo(self): return bool(self._undo)
    @property
    def can_redo(self): return bool(self._redo)
    @property
    def draft(self):
        """Base for the next command, reserving abandoned redo IDs."""
        high = max([self._current.next_id] + [stack.next_id for stack in self._redo])
        return self._current if high == self._current.next_id else replace(self._current, next_id=high)

    @staticmethod
    def apply_many(changes, *, verify=None):
        """Publish validated recipe changes as a single all-or-nothing group."""
        staged = []
        seen = set()
        for history, expected, after in changes:
            if history in seen:
                raise ValueError("Duplicate processing destination.")
            seen.add(history)
            if history._busy or history.current is not expected:
                raise RuntimeError("A destination changed. Reopen the filter.")
            if not isinstance(after, Stack):
                raise TypeError("Expected Stack.")
            if after == expected:
                continue
            if not history._limit:
                raise ValueError("Processing history disabled.")
            undo = (history._undo + [expected])[-history._limit:]
            staged.append((history, expected, after, undo, history._undo, history._redo))
        for history, _, after, undo, _, _ in staged:
            history._undo, history._redo, history._current = undo, [], after
        if staged and verify is not None:
            try:
                verify()
            except BaseException:
                for history, before, _, _, old_undo, old_redo in staged:
                    history._undo, history._redo, history._current = old_undo, old_redo, before
                raise
        return tuple((history, before, after) for history, before, after, *_ in staged)

    def apply(self,operation):
        if self._busy: raise RuntimeError("Reentrant processing command.")
        self._busy=True
        try:
            before=self._current
            base=self.draft
            after=operation(base)
            if after==base: return before
            if not isinstance(after,Stack): raise TypeError("Expected Stack.")
            if after==self._current: return self._current
            if not self._limit: raise ValueError("Processing history disabled.")
            self._undo=(self._undo+[self._current])[-self._limit:]
            self._redo=[];self._current=after
            return after
        finally:
            self._busy=False
    def undo(self):
        if self._busy: raise RuntimeError("Reentrant processing command.")
        if self._undo:
            self._redo.append(self._current);self._current=self._undo.pop()
        return self._current
    def redo(self):
        if self._busy: raise RuntimeError("Reentrant processing command.")
        if self._redo:
            self._undo.append(self._current);self._current=self._redo.pop()
        return self._current
