"""Universal 2D profile; a single original source/stream, samples × traces."""
from dataclasses import dataclass
from enum import StrEnum
import re
from types import MappingProxyType
import numpy as np
from .arrays import FrozenArray
from .coordinates import Axis, AxisKind, NativeCoordinates
from .identity import SourceIdentity, TraceKey, index, text


class Modality(StrEnum):
    TRADITIONAL = "Traditional"
    CLEARVU = "ClearVu"
    SIDEVU = "SideVu"
    SEISMICS = "Seismics"
    GPR = "GPR"
    AIRBORNE = "Airborne radar"


_SAMPLE_KINDS = frozenset(AxisKind) - {AxisKind.ACQUISITION_TIME}
_TRACE_KINDS = {AxisKind.ACQUISITION_TIME, AxisKind.DISTANCE, AxisKind.DEPTH}
AIRBORNE_BIN_STREAMS = ("air:ad1", "air:ad2")


def checked_axes(axes, count, kinds, *, sample=False):
    axes = tuple(axes)
    seen = set()
    for axis in axes:
        if not isinstance(axis, Axis) or axis.kind not in kinds:
            raise ValueError("Axis kind is not valid for this dimension.")
        if axis.kind in seen or axis.values.shape != (count,):
            raise ValueError("Axes must have unique kinds and match the dimension length.")
        seen.add(axis.kind)
        if sample:
            v = axis.values[np.isfinite(axis.values)]
            # Comparisons, not subtraction: unsigned integers cannot wrap.
            if v.size > 1 and not (np.all(v[1:] > v[:-1]) or np.all(v[1:] < v[:-1])):
                raise ValueError("Known sample-axis coordinates must be strictly monotonic.")
    return axes


@dataclass(frozen=True, slots=True, eq=False, init=False)
class PingDepth:
    """Native sample centres linearly spanning the encoded per-ping range.
    Unknown or invalid range endpoints are represented by paired NaNs.
    Bottom depth is independent of acoustic sample range.
    """
    _start: FrozenArray
    _end: FrozenArray
    _counts: FrozenArray
    _bottom: FrozenArray
    def __init__(self,start,end,counts,bottom):
        a,b,d=(np.asarray(x,dtype=np.float64) for x in (start,end,bottom))
        c=np.asarray(counts)
        if c.dtype.kind not in "iu" or c.ndim!=1 or not len(c) or np.any(c<1) or np.any(c>2**31-1):
            raise ValueError("Invalid ping sample counts.")
        if any(x.shape!=c.shape for x in (a,b,d)):
            raise ValueError("Ping geometry lengths differ.")
        known=np.isfinite(a)&np.isfinite(b)
        if np.any(~known & ~(np.isnan(a)&np.isnan(b))) or np.any(known & ((a<0)|(b<=a)|(c<2))) or np.isinf(d).any() or np.any(d<0):
            raise ValueError("Invalid ping depth range or bottom.")
        for k,x in (("_start",a),("_end",b),("_counts",c.astype(np.int64)),("_bottom",d)):
            object.__setattr__(self,k,FrozenArray(x,ndim=1,kinds="iuf"))
    @property
    def start(self): return self._start.values
    @property
    def end(self): return self._end.values
    @property
    def counts(self): return self._counts.values
    @property
    def bottom(self): return self._bottom.values
    def take(self,positions):
        return PingDepth(self.start[positions],self.end[positions],self.counts[positions],self.bottom[positions])
    def sample_position(self,j,depth):
        a,b=self.start[j],self.end[j]
        if not np.isfinite(a) or not a<=depth<=b: return None
        return float((depth-a)/(b-a)*(self.counts[j]-1))

@dataclass(frozen=True, slots=True, eq=False, init=False)
class Profile:
    ping_depth: "PingDepth | None"
    trace_headers: "bytes | None"
    trace_header_sources: "tuple[str, ...] | None"
    segy_delays_ms: "tuple[int, ...] | None"
    segy_native_samples: "int | None"
    companion_sha256: "str | None"
    navigation_sha256: "str | None"
    source: SourceIdentity
    modality: Modality
    amplitude_unit: str
    sample_axes: tuple[Axis, ...]
    trace_axes: tuple[Axis, ...]
    coordinates: NativeCoordinates | None
    _amplitudes: FrozenArray
    _valid: FrozenArray
    _records: FrozenArray
    _positions: MappingProxyType

    def __init__(self, *, source, modality, amplitudes, record_ids, amplitude_unit,
                 sample_axes=(), trace_axes=(), coordinates=None, valid_mask=None, ping_depth=None,
                 trace_headers=None, companion_sha256=None, navigation_sha256=None, trace_header_sources=None,
                 segy_delays_ms=None, segy_native_samples=None):
        if not isinstance(source, SourceIdentity):
            raise TypeError("Profile requires SourceIdentity.")
        modality = Modality(modality)
        text(amplitude_unit, "Amplitude unit")
        raw = amplitudes if isinstance(amplitudes, FrozenArray) else FrozenArray(amplitudes, ndim=2, kinds="iuf")
        if len(raw.shape) != 2 or raw.values.dtype.kind not in "iuf":
            raise ValueError("Expected a two-dimensional numeric sample grid.")
        ns, nt = raw.shape
        if (segy_delays_ms is None) != (segy_native_samples is None):
            raise ValueError("SEG-Y delays and native sample count must be supplied together.")
        if segy_delays_ms is not None:
            if modality is not Modality.SEISMICS or source.stream != "segy:section":
                raise ValueError("SEG-Y delays require a seismic SEG-Y profile.")
            if type(segy_native_samples) is not int or not 1 <= segy_native_samples <= ns:
                raise ValueError("Invalid SEG-Y native sample count.")
            if np.ma.isMaskedArray(segy_delays_ms):
                raise ValueError("Masked SEG-Y delays are not permitted.")
            vals=np.asarray(segy_delays_ms)
            if vals.shape != (nt,) or vals.dtype.kind not in 'iu' or np.any(vals < -32768) or np.any(vals > 32767):
                raise ValueError("Provide one signed 16-bit integer SEG-Y delay per trace.")
            segy_delays_ms=tuple(int(v) for v in vals)
        if trace_headers is not None:
            if (modality != Modality.AIRBORNE or not isinstance(trace_headers, bytes)
                    or len(trace_headers) != 154*nt):
                raise ValueError("Invalid ReflexW radar trace headers or companion identity.")
            if trace_header_sources is None:
                if not isinstance(companion_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",companion_sha256):
                    raise ValueError("Invalid ReflexW companion identity.")
            else:
                trace_header_sources=tuple(trace_header_sources)
                if companion_sha256 is not None or len(trace_header_sources)!=nt or any(
                        not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{64}",v) for v in trace_header_sources):
                    raise ValueError("Invalid per-trace ReflexW companion identities.")
        elif companion_sha256 is not None:
            raise ValueError("Companion identity requires trace headers.")
        elif trace_header_sources is not None:
            raise ValueError("Per-trace companion identities require trace headers.")
        if navigation_sha256 is not None:
            if (modality is not Modality.AIRBORNE
                    or source.stream not in (*AIRBORNE_BIN_STREAMS, "air:segy")
                    or trace_headers is not None
                    or not isinstance(navigation_sha256, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", navigation_sha256)):
                raise ValueError("Invalid airborne navigation identity.")
            if (not isinstance(coordinates, NativeCoordinates) or coordinates.z is None
                    or (coordinates.x_unit, coordinates.y_unit, coordinates.z_unit) != ("m", "m", "m")
                    or (source.stream in AIRBORNE_BIN_STREAMS
                        and (coordinates.crs is not None or coordinates.vertical_reference is not None))
                    or not all(np.isfinite(axis).all()
                               for axis in (coordinates.x, coordinates.y, coordinates.z))):
                raise ValueError("Airborne navigation requires finite XYZ in metres and native BIN navigation must have unassigned references.")
        if ns == 0 or nt == 0:
            raise ValueError("Profile requires at least one sample and one trace.")
        if np.ma.isMaskedArray(record_ids):
            raise ValueError("Masked record IDs are not permitted.")
        if not isinstance(record_ids, np.ndarray):
            record_ids = [index(r) for r in record_ids]
        ids = np.asarray(record_ids)
        if ids.shape != (nt,) or ids.dtype.kind not in "iu":
            raise ValueError("Provide one explicit integer record ID per trace.")
        if np.any(ids < 0) or np.any(ids > np.iinfo(np.int64).max):
            raise ValueError("Record IDs must be nonnegative int64 values.")
        ids = ids.astype(np.int64, copy=False)
        positions = {int(record): i for i, record in enumerate(ids)}
        if len(positions) != nt:
            raise ValueError("Original record IDs must be unique in a source stream.")
        # Integer samples are finite by construction. Avoid allocating a full
        # temporary Boolean array (and complement) when importing integer sonar.
        integer_samples = raw.values.dtype.kind in "iu"
        if valid_mask is None:
            valid = np.ones(raw.shape, dtype=bool) if integer_samples else np.isfinite(raw.values)
        else:
            if np.ma.isMaskedArray(valid_mask):
                raise TypeError("Validity must be a plain Boolean array.")
            valid = valid_mask.values if isinstance(valid_mask, FrozenArray) else np.asarray(valid_mask)
            if valid.dtype.kind != "b" or valid.shape != raw.shape:
                raise ValueError("Validity must be Boolean and match amplitudes.")
            if not integer_samples:
                samples = raw.values
                with np.nditer([samples, valid], flags=["external_loop", "buffered"],
                               buffersize=262144) as blocks:
                    for values, flags in blocks:
                        if np.any(flags & ~np.isfinite(values)):
                            raise ValueError("Nonfinite amplitudes cannot be marked valid.")
        sample_axes = checked_axes(sample_axes, ns, _SAMPLE_KINDS, sample=True)
        trace_axes = checked_axes(trace_axes, nt, _TRACE_KINDS)
        if segy_delays_ms is not None:
            axes=[a for a in sample_axes if a.kind is AxisKind.TWO_WAY_TIME and a.unit == 'ms']
            if len(axes)!=1 or ns<2:
                raise ValueError("SEG-Y delays require a uniform millisecond time axis.")
            times=axes[0].values.astype(float);dt=times[1]-times[0]
            if not np.isfinite(times).all() or dt<=0 or not np.allclose(np.diff(times),dt,rtol=1e-8,atol=1e-10):
                raise ValueError("SEG-Y delay axis must be uniform and increasing.")
            for j,delay in enumerate(segy_delays_ms):
                pos=(delay-times[0])/dt;k=round(pos)
                if abs(pos-k)>1e-6 or k<0 or k+segy_native_samples>ns:
                    raise ValueError("SEG-Y delay does not align with the time grid.")
                if valid[:k,j].any() or valid[k+segy_native_samples:,j].any():
                    raise ValueError("Samples outside the native SEG-Y trace must be invalid.")
        if coordinates is not None and (not isinstance(coordinates, NativeCoordinates) or coordinates.x.shape != (nt,)):
            raise ValueError("Native coordinates must match the trace count.")
        if ping_depth is not None:
            if not isinstance(ping_depth, PingDepth) or modality not in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU) or len(ping_depth.counts)!=nt or np.any(ping_depth.counts>ns):
                raise ValueError("Invalid per-ping depth geometry.")
            for j,n in enumerate(ping_depth.counts):
                if valid[int(n):,j].any(): raise ValueError("Padding must be invalid.")
        mask = valid_mask if isinstance(valid_mask, FrozenArray) else FrozenArray(valid, ndim=2, kinds="b")
        for name, value in (("segy_delays_ms",segy_delays_ms), ("segy_native_samples",segy_native_samples), ("trace_headers",trace_headers), ("trace_header_sources",trace_header_sources), ("companion_sha256",companion_sha256), ("navigation_sha256",navigation_sha256), ("ping_depth", ping_depth), ("source", source), ("modality", modality), ("amplitude_unit", amplitude_unit), ("sample_axes", sample_axes), ("trace_axes", trace_axes), ("coordinates", coordinates), ("_amplitudes", raw), ("_valid", mask), ("_records", FrozenArray(ids, ndim=1, kinds="i")), ("_positions", MappingProxyType(positions))):
            object.__setattr__(self, name, value)

    def with_airborne_navigation(self, coordinates, sha256):
        """Reuse the original sample snapshots with explicit native navigation."""
        if (self.modality is not Modality.AIRBORNE or self.source.stream not in AIRBORNE_BIN_STREAMS
                or self.coordinates is not None):
            raise ValueError("Navigation attachment requires an airborne BIN profile without coordinates.")
        if not np.array_equal(self.record_ids, np.arange(1, self.shape[1] + 1)):
            raise ValueError("Navigation attachment requires the original trace order.")
        if sha256 is None or coordinates is None:
            raise ValueError("Navigation requires coordinates and a source digest.")
        return Profile(
            source=self.source, modality=self.modality, amplitudes=self._amplitudes,
            record_ids=self.record_ids, amplitude_unit=self.amplitude_unit,
            sample_axes=self.sample_axes, trace_axes=self.trace_axes,
            coordinates=coordinates, valid_mask=self._valid, ping_depth=self.ping_depth,
            trace_headers=self.trace_headers, companion_sha256=self.companion_sha256,
            navigation_sha256=sha256,
        )

    @property
    def amplitudes(self):
        return self._amplitudes.values

    @property
    def valid_mask(self):
        return self._valid.values

    @property
    def record_ids(self):
        return self._records.values

    @property
    def shape(self):
        return self._amplitudes.shape

    def key_at(self, position):
        position = index(position, "Trace position")
        if position >= self.shape[1]:
            raise IndexError("Trace position outside profile.")
        return TraceKey(self.source, int(self.record_ids[position]))

    def position_of(self, key):
        if not isinstance(key, TraceKey):
            raise TypeError("Expected TraceKey.")
        return self._positions.get(key.record) if key.source == self.source else None

    def take_traces(self, positions):
        """In-memory subset/reorder for identity validation, not a Cut/Merge command."""
        positions = [index(p, "Trace position") for p in positions]
        if not positions or len(set(positions)) != len(positions):
            raise ValueError("Select at least one unique trace position.")
        if max(positions) >= self.shape[1]:
            raise IndexError("Trace position outside profile.")
        return Profile(source=self.source, modality=self.modality,
                       amplitudes=self.amplitudes[:, positions], record_ids=self.record_ids[positions],
                       amplitude_unit=self.amplitude_unit, sample_axes=self.sample_axes,
                       trace_axes=tuple(a.take(positions) for a in self.trace_axes),
                       coordinates=None if self.coordinates is None else self.coordinates.take(positions),
                       valid_mask=self.valid_mask[:, positions], ping_depth=None if self.ping_depth is None else self.ping_depth.take(positions),
                       trace_headers=None if self.trace_headers is None else b"".join(self.trace_headers[i*154:(i+1)*154] for i in positions),
                       companion_sha256=self.companion_sha256,navigation_sha256=self.navigation_sha256,
                       trace_header_sources=None if self.trace_header_sources is None else tuple(self.trace_header_sources[i] for i in positions),
                       segy_delays_ms=None if self.segy_delays_ms is None else tuple(self.segy_delays_ms[i] for i in positions),
                       segy_native_samples=self.segy_native_samples)
