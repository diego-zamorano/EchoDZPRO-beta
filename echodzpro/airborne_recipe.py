"""Source-bound frozen surface and geometry for airborne migration recipes."""
from dataclasses import dataclass
import math
import hashlib
import numpy as np
from .domain import AxisKind, Modality
from .filters1d import sample_rate


def _geometry_digest(profile):
    """Bind the frozen recipe to the actual navigation and distance axes."""
    digest=hashlib.sha256()
    c=profile.coordinates
    if c is not None:
        for value in (c.x_unit,c.y_unit,c.crs or ''):
            digest.update(value.encode('utf8')+b'\0')
        for values in (c.x,c.y,c.horizontal_valid):
            a=np.ascontiguousarray(values)
            digest.update(a.dtype.str.encode('ascii')+b'\0'+a.tobytes())
    for axis in profile.trace_axes:
        if axis.kind is AxisKind.DISTANCE:
            digest.update(str(axis.kind).encode()+b'\0'+axis.unit.encode()+b'\0')
            digest.update(np.ascontiguousarray(axis.values).tobytes())
    return digest.hexdigest()


@dataclass(frozen=True)
class AirborneMigration:
    source: str
    stream: str
    ns: int
    t0: float
    dt: float
    horizon_id: int
    rows: tuple
    velocity: float
    height: float
    aperture: float
    gap: float
    spacing: float
    epsg: int
    geometry_sha256: str

    def __post_init__(self):
        object.__setattr__(self, 'rows', tuple(tuple(r) for r in self.rows))
        if (not isinstance(self.source, str) or not isinstance(self.stream, str)
            or type(self.ns) is not int or self.ns < 2
            or type(self.horizon_id) is not int or self.horizon_id < 1
            or type(self.epsg) is not int or self.epsg < 0
            or not isinstance(self.geometry_sha256,str) or len(self.geometry_sha256)!=64
            or any(isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v)
                   for v in (self.t0,self.dt,self.velocity,self.height,self.aperture,self.gap,self.spacing))
            or self.dt <= 0 or not 0 < self.velocity <= .299792458 or self.height < 0
            or self.aperture <= 0 or self.gap <= 0 or not 0 <= self.spacing <= self.gap):
            raise ValueError('Invalid airborne migration geometry.')
        if (not self.rows or any(len(row)!=2 or type(row[0]) is not int or
             (row[1] is not None and (isinstance(row[1],bool) or not isinstance(row[1],(int,float)) or not math.isfinite(row[1])))
             for row in self.rows) or len({row[0] for row in self.rows}) != len(self.rows)
             or sum(row[1] is not None for row in self.rows)<3):
            raise ValueError('Surface horizon requires at least three finite, distinct records.')

    @classmethod
    def capture(cls,catalog,horizon_id,velocity,height,aperture,gap,spacing,epsg):
        p=catalog.profile
        if p.modality is not Modality.AIRBORNE or catalog.unit != 'ns':
            raise ValueError('A surface horizon from the current airborne profile is required.')
        surface=catalog.project(horizon_id)[0]
        axis=next(a for a in p.sample_axes if a.kind is AxisKind.TWO_WAY_TIME)
        conversion={'s':1e9,'ms':1e6,'us':1e3,'ns':1.}[axis.unit]
        rows=tuple((int(record), None if not np.isfinite(surface[j]) else float(surface[j]))
                   for j,record in enumerate(p.record_ids))
        return cls(p.source.sha256,p.source.stream,p.shape[0],float(axis.values[0])*conversion,
                   1e9/sample_rate(p),int(horizon_id),rows,float(velocity),float(height),
                   float(aperture),float(gap),float(spacing),int(epsg),_geometry_digest(p))

    def validate(self,profile):
        if profile.modality is not Modality.AIRBORNE:
            raise ValueError('Airborne migration requires an airborne profile.')
        axis=next(a for a in profile.sample_axes if a.kind is AxisKind.TWO_WAY_TIME)
        conv={'s':1e9,'ms':1e6,'us':1e3,'ns':1.}[axis.unit]
        if (profile.source.sha256 != self.source or profile.source.stream != self.stream
            or profile.shape[0] != self.ns or not math.isclose(float(axis.values[0])*conv,self.t0,abs_tol=1e-9)
            or not math.isclose(1e9/sample_rate(profile),self.dt,rel_tol=1e-8)
            or tuple(int(i) for i in profile.record_ids) != tuple(r[0] for r in self.rows)
            or _geometry_digest(profile) != self.geometry_sha256):
            raise ValueError('Frozen surface does not match original source, trace order, or time axis.')

    def surface(self,profile):
        self.validate(profile)
        return np.asarray([np.nan if r[1] is None else r[1] for r in self.rows],dtype=float)

    def dump(self):
        return {key:getattr(self,key) for key in self.__dataclass_fields__}
