"""Immutable, ordered pointwise processing recipes; original is never editable.

Pointwise layers and trace-local seismic filters. Time filters require full traces.
"""
from dataclasses import dataclass, replace
from enum import StrEnum
from numbers import Real
import math
import numpy as np
from . import filters1d, gains, spatial, migration, radar_filters
from .horizon_layers import Frozen, MUTES
from .trace_qc import Selection

PARAMS = {**radar_filters.PARAMS, **filters1d.PARAMS, **gains.PARAMS, **spatial.PARAMS, **migration.PARAMS}

class Operation(StrEnum):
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
    KIRCHHOFF = migration.KIRCHHOFF
    DIFFRACTION = migration.STACK
    EXPERIMENTAL = migration.EXPERIMENTAL
    STRIPE = spatial.STRIPE
    RUNNING = spatial.MEAN
    SUBTRACT = spatial.SUB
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
    HORIZONTAL = "X-distance decay(db)"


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
    value: float | tuple[float,...] | Frozen | Selection
    visible: bool = True
    locked: bool = False

    def __post_init__(self):
        if type(self.id) is not int or self.id<1:
            raise ValueError("Positive layer ID required.")
        object.__setattr__(self,"operation",Operation(self.operation))
        if self.operation is Operation.EXCLUDE:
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
            if self.operation is not Operation.TOP and frozen.shape!="cosine":
                raise ValueError("Only Top Mute supports non-cosine transitions.")
            object.__setattr__(self,"value",frozen)
        elif self.operation in PARAMS:
            if not isinstance(self.value,(tuple,list)) or len(self.value)!=len(PARAMS[self.operation]):
                raise ValueError("Invalid filter parameter count.")
            object.__setattr__(self,"value",tuple(number(x) for x in self.value))
        else:
            object.__setattr__(self,"value",number(self.value))
        if type(self.visible) is not bool or type(self.locked) is not bool:
            raise TypeError("Layer flags must be Boolean.")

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

    def add(self,operation,value):
        return Stack(self.layers+(Layer(self.next_id,operation,value),),self.next_id+1)

    def properties(self,id,**changes):
        l=self.get(id)
        if not set(changes)<= {"value","visible","locked"}:
            raise ValueError("Unknown editable layer property.")
        if l.locked and "value" in changes:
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
        return any(l.visible and (l.operation in PARAMS or l.operation in MUTES or l.operation is Operation.EXCLUDE) for l in self.layers)

    @property
    def spatial_grid(self):
        return any(l.visible and (l.operation in spatial.PARAMS or l.operation in migration.PARAMS) for l in self.layers)

    @property
    def radar_grid(self):
        return any(l.visible and l.operation in radar_filters.GRID for l in self.layers)

    def validate_profile(self,profile):
        from .domain import Modality
        for layer in self.layers:
            if profile.modality is Modality.AIRBORNE:
                if layer.operation not in radar_filters.AIRBORNE_OPERATIONS:
                    raise ValueError("This operation is unavailable for airborne radar.")
            elif layer.operation in radar_filters.PARAMS:
                if profile.modality is not Modality.GPR:
                    raise ValueError("Radar filters require a GPR profile.")
            elif profile.modality is Modality.GPR and layer.operation not in (Operation.GAIN,Operation.OFFSET):
                raise ValueError("Use radar filters with MHz and ns units on GPR profiles.")
        if sum(l.operation in migration.PARAMS for l in self.layers)>1:
            raise ValueError("Use one migration per profile.")
        if self.spatial_grid:
            margin=sum(spatial.halo(l.operation,l.value) for l in self.layers if l.visible and l.operation in spatial.PARAMS)
            if margin*profile.shape[0]>2000000:
                raise ValueError("Combined spatial windows exceed the block memory budget.")
        for i,l in enumerate(self.layers):
            if l.operation in spatial.DROPOUT and i!=0:
                raise ValueError("Dropout detection must be first, before any mute or processing layer.")
        for layer in self.layers:
            if layer.operation in MUTES or layer.operation is Operation.EXCLUDE:
                layer.value.validate(profile)
        if any(l.operation in PARAMS for l in self.layers):
            fs=filters1d.sample_rate(profile)
            for l in self.layers:
                if l.operation in radar_filters.PARAMS:radar_filters.validate(l.operation,l.value,fs,profile.shape[0])
                elif l.operation in filters1d.PARAMS:filters1d.validate(l.operation,l.value,fs,profile.shape[0])
                elif l.operation in migration.PARAMS:
                    migration.geometry(profile,l.value)
                    if l.operation == migration.EXPERIMENTAL and any(l.value[3:7]):
                        raise ValueError("Experimental sum needs zero offset, fixed aperture and no anti-alias.")
                elif l.operation in spatial.PARAMS:spatial.validate(l.operation,l.value,fs,profile.shape[0])
                elif l.operation in gains.PARAMS:gains.validate(l.operation,l.value,fs,profile.shape[0])
            if any(l.operation == gains.HORIZONTAL for l in self.layers):gains.profile_distance(profile)

    def distance(self,profile):
        return gains.profile_distance(profile) if any(l.visible and l.operation==gains.HORIZONTAL for l in self.layers) else None

    def paste(self,source,*,destination=None,bottom_id=None):
        """Append portable recipes with fresh IDs; no source data copied."""
        if not isinstance(source,Stack):raise TypeError("Expected Stack.")
        if any((l.operation in MUTES and l.operation is not Operation.TOP)
               or l.operation is Operation.EXCLUDE or l.operation in migration.PARAMS for l in source.layers):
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

    def evaluate(self,data,valid=None,*,fs=None,distance=None,records=None,offset=0,total=None,backgrounds=None,protected=None,check=None,progress=None):
        """Derived float64 copy, NaN for invalid/overflow; never fill missing data."""
        a=np.array(data,dtype=np.float64,copy=True)
        if valid is not None:
            v=np.asarray(valid)
            if v.shape!=a.shape or v.dtype.kind!="b":
                raise ValueError("Invalid mask.")
            a[~v]=np.nan
        a[~np.isfinite(a)]=np.nan
        partial = ~np.isfinite(a).all(axis=0) if any(l.operation==radar_filters.PARTIAL for l in self.layers) else None
        if self.radar_grid and (offset or (total is not None and total!=a.shape[1])):
            raise ValueError("Radar neighbourhood filters require the original full grid.")
        with np.errstate(over="ignore",invalid="ignore"):
            for number,l in enumerate(self.layers):
                if check:
                    check()
                if l.visible:
                    if l.operation in radar_filters.PARAMS:
                        callback = (lambda i,n:progress(number+i/n,len(self.layers))) if progress else None
                        a=radar_filters.apply(l.operation,l.value,fs,a,records=records,
                                              partial=partial,check=check,progress=callback)
                    elif l.operation is Operation.EXCLUDE:
                        l.value.apply(a,records)
                    elif l.operation in MUTES:
                        a=l.value.apply(l.operation,a,records)
                    elif l.operation is Operation.GAIN:
                        a*=l.value
                    elif l.operation is Operation.OFFSET:
                        a+=l.value
                    elif l.operation in migration.PARAMS:
                        raise ValueError("Migration needs the metric profile grid.")
                    elif l.operation is Operation.RMS_MUTE:
                        from .dropout import detect
                        floor=None if backgrounds is None else backgrounds.get(l.id)
                        spatial.validate(l.operation,l.value,fs,len(a))
                        a,protected,_=detect(a,fs,l.value,records,floor)
                        a=a.astype(np.float32).astype(float)
                    elif l.operation in spatial.PARAMS:
                        a=spatial.apply(l.operation,l.value,fs,a,offset=offset,total=total,records=records,
                                        background=None if backgrounds is None else backgrounds.get(l.id))
                    elif l.operation in gains.PARAMS:
                        a=gains.apply(l.operation,l.value,fs,a,distance=distance)
                    else:
                        a=filters1d.apply(l.operation,l.value,fs,a)
                    a[~np.isfinite(a)]=np.nan
                    if protected is not None:a[protected & np.isfinite(a)]=0.
        return a

    def dump(self):
        return {"next_id":self.next_id,"layers":[{"id":l.id,"operation":str(l.operation),
                "value":l.value.dump() if isinstance(l.value,(Frozen,Selection)) else list(l.value) if isinstance(l.value,tuple) else l.value,"visible":l.visible,"locked":l.locked} for l in self.layers]}

    @classmethod
    def load(cls,obj):
        if not isinstance(obj,dict) or set(obj)!={"next_id","layers"} or not isinstance(obj["layers"],list) or len(obj["layers"])>128:
            raise ValueError("Invalid processing manifest.")
        rows=[]
        for row in obj["layers"]:
            if not isinstance(row,dict) or set(row)!={"id","operation","value","visible","locked"}:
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
    def apply(self,operation):
        if self._busy: raise RuntimeError("Reentrant processing command.")
        self._busy=True
        try:
            before=self._current
            high=max([before.next_id]+[s.next_id for s in self._redo])
            base=before if high==before.next_id else replace(before,next_id=high)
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
