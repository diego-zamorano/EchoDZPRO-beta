"""Immutable, source-keyed horizon snapshots. No interpolation or GUI."""
from dataclasses import InitVar, dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType
from numbers import Real
import math
import re
import numpy as np
from echodzpro.domain import Profile, Modality, AxisKind, TraceKey
from echodzpro.domain.identity import index, text


def pick_factor(profile, unit):
    if profile.modality in (Modality.GPR, Modality.AIRBORNE):
        return {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1.}[unit]
    return _FACTORS[unit]


class PickingDisabled(ValueError):
    pass


class Role(StrEnum):
    BATHYMETRY = "bathymetry"
    HORIZON = "horizon"


class Provenance(StrEnum):
    MANUAL = "manual"
    INTERPOLATED = "interpolated"
    SMART = "smart"
    AUTOMATIC = "automatic"
    IMPORTED = "imported"

def signed_time_allowed(profile):
    return (profile.modality is Modality.AIRBORNE or
            (profile.modality is Modality.SEISMICS and profile.source.stream == "segy:section"
             and getattr(profile, "segy_delays_ms", None) is not None))


def number(value, label, *, nonnegative=True):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise TypeError(f"{label} must be a real number.")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{label} must be finite.")
    if nonnegative and value < 0:
        raise ValueError(f"{label} must be finite and nonnegative.")
    return value


@dataclass(frozen=True, slots=True)
class Pick:
    value: float
    provenance: Provenance = Provenance.MANUAL
    uncertainty: float | None = None
    _signed_time: InitVar[bool] = field(default=False, kw_only=True)

    def __post_init__(self, _signed_time):
        object.__setattr__(self, "value", number(self.value, "Pick value", nonnegative=not _signed_time))
        object.__setattr__(self, "provenance", Provenance(self.provenance))
        if self.uncertainty is not None:
            object.__setattr__(self, "uncertainty", number(self.uncertainty, "Uncertainty"))

    @classmethod
    def for_profile(cls, profile, value, provenance=Provenance.MANUAL, uncertainty=None):
        """Construct a pick in the profile's canonical coordinates."""
        return cls(value, provenance, uncertainty, _signed_time=signed_time_allowed(profile))


_PALETTE = ("#00B9D6", "#F09A24", "#D94E9A", "#44B865", "#9064DF", "#E24E4E", "#337DC9", "#C3AD24")
_FACTORS = {"s": 1000., "ms": 1., "us": .001, "ns": .000001, "m": 1., "km": 1000., "ft": .3048}


@dataclass(frozen=True, slots=True)
class Horizon:
    id: int
    name: str
    color: str
    role: Role
    visible: bool
    locked: bool
    picks: MappingProxyType
    data_revision: int = 0

    @property
    def label(self):
        return f"P{self.id}"

    @property
    def protected(self):
        return self.role is Role.BATHYMETRY


def distinct_color(preferred, horizons):
    used={h.color.upper() for h in horizons}
    for color in (preferred,*_PALETTE):
        if color.upper() not in used:
            return color
    # Odd step visits each 24-bit RGB value once.
    for i in range(1,2**24+1):
        color=f"#{(i*0x9E3779)&0xFFFFFF:06X}"
        if color not in used:
            return color
    raise ValueError("No distinct horizon color available.")


def _new_horizon(id, name, role):
    return Horizon(id, text(name, "Horizon name"), _PALETTE[(id-1) % len(_PALETTE)],
                   role, True, False, MappingProxyType({}))


@dataclass(frozen=True, slots=True, init=False, eq=False)
class PickingCatalog:
    """Catalog bound to one original Profile; edits return a new snapshot.

    Canonical coordinates: instrument time ns for radar; TWT ms for seismic; depth m for RSD. Uncertainty
    uses the same units. None erases a point; absent points project as NaN.
    """
    profile: Profile
    horizons: tuple[Horizon, ...]
    active_id: int
    next_id: int
    revision: int
    unit: str
    _axis_kind: AxisKind
    _axis_reference: str | None
    _axis: tuple
    _known: tuple
    _indices: tuple
    _snapshot_identity: object

    def __init__(self, profile):
        if not isinstance(profile, Profile):
            raise TypeError("Expected Profile.")
        if profile.modality is Modality.SIDEVU:
            raise PickingDisabled(f"Picking is disabled in {profile.modality}.")
        radar = profile.modality in (Modality.GPR, Modality.AIRBORNE)
        timed = radar or profile.modality is Modality.SEISMICS
        kind = AxisKind.TWO_WAY_TIME if timed else AxisKind.DEPTH
        axes = [a for a in profile.sample_axes if a.kind is kind]
        if not axes and profile.ping_depth is None:
            raise ValueError(f"Picking requires an explicit {kind.value} axis.")
        axis = axes[0] if axes else None
        with np.errstate(over="ignore", invalid="ignore"):
            vals = axis.values.astype(np.float64) * pick_factor(profile, axis.unit) if axis is not None else np.array([0.])
        if np.isinf(vals).any():
            raise ValueError("Picking axis conversion overflow.")
        ix = np.flatnonzero(np.isfinite(vals))
        known = vals[ix]
        if not len(ix):
            raise ValueError("Picking requires known coordinates.")
        if not signed_time_allowed(profile) and np.any(known < 0):
            raise ValueError("Picking requires nonnegative known coordinates.")
        if len(known) > 1 and known[0] > known[-1]:
            ix, known = ix[::-1], known[::-1]
        if np.any(known[1:] <= known[:-1]):
            raise ValueError("Picking axis loses precision during conversion.")
        role = Role.HORIZON if timed else Role.BATHYMETRY
        for name, value in dict(profile=profile, horizons=(_new_horizon(1, "Horizon 1" if timed else "Bottom", role),),
                                active_id=1, next_id=2, revision=0, unit="ns" if radar else "ms" if timed else "m",
                                _axis_kind=kind, _axis_reference=axis.reference if axis is not None else "per-ping acoustic range",
                                _axis=tuple(vals), _known=tuple(known), _indices=tuple(map(int,ix)),
                                _snapshot_identity=object()).items():
            object.__setattr__(self, name, value)

    def _copy(self, **changes):
        changes.setdefault("_snapshot_identity", object())
        new = object.__new__(type(self))
        for name in self.__slots__:
            object.__setattr__(new, name, changes.get(name, getattr(self, name)))
        return new

    def _with_navigation(self, profile):
        if (self.profile.modality is not Modality.AIRBORNE
                or profile.modality is not self.profile.modality
                or profile.source != self.profile.source):
            raise ValueError("Navigation must retain the original airborne source.")
        return self._copy(profile=profile, _snapshot_identity=self._snapshot_identity)

    def get(self, id):
        id = index(id, "Horizon ID")
        for h in self.horizons:
            if h.id == id:
                return h
        raise KeyError(f"Unknown horizon P{id}.")

    def _update(self, horizon):
        return self._copy(horizons=tuple(horizon if h.id == horizon.id else h for h in self.horizons),
                          revision=self.revision+1)

    def add(self, name=None, *, color=None):
        id = index(self.next_id, "Next horizon ID")
        h = _new_horizon(id, f"Horizon {id}" if name is None else name, Role.HORIZON)
        if color is not None and (not isinstance(color, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color)):
            raise ValueError("Color must be #RRGGBB.")
        h=replace(h,color=distinct_color(color or h.color,self.horizons))
        return self._copy(horizons=self.horizons+(h,), active_id=id,
                          next_id=id+1, revision=self.revision+1)

    def select(self, id):
        h = self.get(id)
        return self if self.active_id == h.id else self._copy(active_id=h.id)

    def properties(self, id, **changes):
        h = self.get(id)
        if set(changes) - {"name", "color", "visible", "locked"}:
            raise ValueError("Unsupported or protected horizon property.")
        if "name" in changes:
            text(changes["name"], "Horizon name")
        if "color" in changes:
            c = changes["color"]
            if not isinstance(c, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", c):
                raise ValueError("Color must be #RRGGBB.")
            if any(h.id!=id and h.color.lower()==c.lower() for h in self.horizons):
                raise ValueError("Another horizon already uses this color.")
        for k in ("visible", "locked"):
            if k in changes and type(changes[k]) is not bool:
                raise TypeError(f"{k} must be bool.")
        updated = replace(h, **changes)
        return self if updated == h else self._update(updated)

    def delete(self, id):
        h = self.get(id)
        if h.protected or h.locked or len(self.horizons) == 1:
            raise ValueError("Cannot delete protected, locked or last horizon.")
        left = tuple(x for x in self.horizons if x.id != h.id)
        active = left[0].id if self.active_id == h.id else self.active_id
        return self._copy(horizons=left, active_id=active, revision=self.revision+1)

    def _supports(self, position, value, mask):
        if self.profile.ping_depth is not None:
            x=self.profile.ping_depth.sample_position(position,value)
            if x is None: return False
            nearest=round(x)
            if abs(x-nearest)<=1e-9: x=float(nearest)
            a,b=int(np.floor(x)),int(np.ceil(x))
            return bool(mask[a,position] and mask[b,position])
        from bisect import bisect_left
        i = bisect_left(self._known, value)
        if i < len(self._known) and self._known[i] == value:
            return bool(mask[self._indices[i], position])
        if i == 0 or i == len(self._known):
            return False
        a, b = self._indices[i-1], self._indices[i]
        return abs(a-b) == 1 and bool(mask[a,position] and mask[b,position])

    def _edit(self, id, updates, *, bottom):
        h = self.get(id)
        if h.locked or h.protected != bottom:
            raise ValueError("Locked horizon or wrong editing pathway.")
        values = dict(h.picks)
        seen = set()
        mask = self.profile.valid_mask
        # All checks precede publication; old snapshot remains unchanged.
        for key, pick in updates:
            if not isinstance(key, TraceKey):
                raise TypeError("Edits require original TraceKey.")
            if key in seen:
                raise ValueError("Duplicate trace key in one edit.")
            seen.add(key)
            pos = self.profile.position_of(key)
            if pos is None:
                raise ValueError("Trace outside original source/channel catalog.")
            if pick is None:
                values.pop(key, None)
            elif isinstance(pick, Pick):
                if not self._supports(pos, pick.value, mask):
                    raise ValueError("Pick outside valid sampled support.")
                values[key] = pick
            else:
                raise TypeError("Expected Pick or None for a gap.")
        if values == h.picks:
            return self
        return self._update(replace(h, picks=MappingProxyType(values), data_revision=h.data_revision+1))

    def edit(self, id, updates):
        return self._edit(id, updates, bottom=False)

    def edit_bottom(self, updates):
        """Dedicated RSD bottom pathway; respects lock and sample support."""
        return self._edit(1, updates, bottom=True)

    def clear(self, id):
        h = self.get(id)
        if h.protected or h.locked:
            raise ValueError("Cannot clear protected or locked horizon.")
        return self.edit(id, ((k, None) for k in h.picks))

    def project(self, id, profile=None):
        """Return values, provenance and uncertainty in a compatible view's order."""
        h = self.get(id)
        profile = self.profile if profile is None else profile
        if not isinstance(profile, Profile):
            raise TypeError("Expected Profile.")
        if profile.modality != self.profile.modality or profile.source != self.profile.source:
            raise ValueError("Incompatible source or modality.")
        if self.profile.ping_depth is not None:
            g=profile.ping_depth
            original=self.profile.ping_depth
            if g is None: raise ValueError("Missing per-ping geometry.")
            positions=[self.profile.position_of(profile.key_at(i)) for i in range(profile.shape[1])]
            if any(i is None for i in positions): raise ValueError("Unknown original trace.")
            for k in ("start","end","counts","bottom"):
                if not np.array_equal(getattr(g,k),getattr(original,k)[positions],equal_nan=True):
                    raise ValueError("Incompatible per-ping geometry.")
        else:
            axes = [a for a in profile.sample_axes if a.kind is self._axis_kind]
            if not axes or axes[0].reference != self._axis_reference:
                raise ValueError("Incompatible picking axis.")
            with np.errstate(over="ignore", invalid="ignore"):
                vals = axes[0].values.astype(np.float64)*pick_factor(profile, axes[0].unit)
            if not np.array_equal(vals, self._axis, equal_nan=True):
                raise ValueError("Incompatible sample geometry.")
        n = profile.shape[1]
        values = np.full(n, np.nan)
        uncertainty = np.full(n, np.nan)
        provenance = [None]*n
        for i, record in enumerate(profile.record_ids):
            key = TraceKey(profile.source, int(record))
            if self.profile.position_of(key) is None:
                raise ValueError("View includes unknown original trace.")
            p = h.picks.get(key)
            if p is not None:
                values[i] = p.value
                provenance[i] = p.provenance
                if p.uncertainty is not None:
                    uncertainty[i] = p.uncertainty
        # Independent output arrays cannot modify catalog.
        return values, tuple(provenance), uncertainty
