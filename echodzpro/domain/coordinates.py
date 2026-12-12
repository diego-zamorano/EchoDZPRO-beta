"""Explicit quantities and native coordinates; never infer CRS, datum or units."""
from dataclasses import dataclass
from enum import StrEnum
import numpy as np
from .arrays import FrozenArray
from .identity import text


class AxisKind(StrEnum):
    TWO_WAY_TIME = "two_way_time"
    ONE_WAY_TIME = "one_way_time"
    ACQUISITION_TIME = "acquisition_time"
    DISTANCE = "distance"
    DEPTH = "depth"
    SLANT_RANGE = "slant_range"
    SAMPLE_INDEX = "sample_index"


_UNITS = {
    AxisKind.TWO_WAY_TIME: {"s", "ms", "us", "ns"},
    AxisKind.ONE_WAY_TIME: {"s", "ms", "us", "ns"},
    AxisKind.ACQUISITION_TIME: {"s", "ms", "us", "ns"},
    AxisKind.DISTANCE: {"m", "km", "ft"},
    AxisKind.DEPTH: {"m", "km", "ft"},
    AxisKind.SLANT_RANGE: {"m", "km", "ft"},
    AxisKind.SAMPLE_INDEX: {"1"},
}


def vector(values):
    # Preserve input numeric precision and endian; NaN is explicit missing data.
    a = FrozenArray(values, ndim=1, kinds="iuf")
    if np.isinf(a.values).any():
        raise ValueError("Coordinates cannot contain infinity; use NaN for missing values.")
    return a


@dataclass(frozen=True, slots=True, eq=False, init=False)
class Axis:
    kind: AxisKind
    unit: str
    reference: str | None
    _values: FrozenArray

    def __init__(self, kind, values, unit, reference=None):
        kind = AxisKind(kind)
        if unit not in _UNITS[kind]:
            raise ValueError(f"Invalid unit for {kind}: {unit!r}.")
        if reference is not None:
            text(reference, "Axis reference")
        a = vector(values)
        if kind is AxisKind.SAMPLE_INDEX and (a.values.dtype.kind not in "iu" or np.any(a.values < 0)):
            raise ValueError("Sample indices must be nonnegative integers.")
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "unit", unit)
        object.__setattr__(self, "reference", reference)
        object.__setattr__(self, "_values", a)

    @property
    def values(self):
        return self._values.values

    def take(self, positions):
        return Axis(self.kind, self.values[positions], self.unit, self.reference)


@dataclass(frozen=True, slots=True, eq=False, init=False)
class NativeCoordinates:
    x_unit: str
    y_unit: str
    crs: str | None
    z_unit: str | None
    vertical_reference: str | None
    _x: FrozenArray
    _y: FrozenArray
    _z: FrozenArray | None

    def __init__(self, x, y, *, x_unit, y_unit, crs=None, z=None, z_unit=None, vertical_reference=None):
        for label, value in (("X unit", x_unit), ("Y unit", y_unit)):
            text(value, label)
        for label, value in (("CRS", crs), ("Z unit", z_unit), ("Vertical reference", vertical_reference)):
            if value is not None:
                text(value, label)
        if (z is None) != (z_unit is None) or (z is None and vertical_reference is not None):
            raise ValueError("Z coordinates require an explicit unit; vertical reference requires Z.")
        xx, yy = vector(x), vector(y)
        zz = None if z is None else vector(z)
        if xx.shape != yy.shape or (zz is not None and zz.shape != xx.shape):
            raise ValueError("Native coordinate vectors must have identical shapes.")
        for name, value in (("x_unit", x_unit), ("y_unit", y_unit), ("crs", crs), ("z_unit", z_unit), ("vertical_reference", vertical_reference), ("_x", xx), ("_y", yy), ("_z", zz)):
            object.__setattr__(self, name, value)

    @property
    def x(self):
        return self._x.values

    @property
    def y(self):
        return self._y.values

    @property
    def z(self):
        return None if self._z is None else self._z.values

    @property
    def horizontal_valid(self):
        return np.isfinite(self.x) & np.isfinite(self.y)

    def take(self, positions):
        return NativeCoordinates(self.x[positions], self.y[positions], x_unit=self.x_unit, y_unit=self.y_unit, crs=self.crs, z=None if self.z is None else self.z[positions], z_unit=self.z_unit, vertical_reference=self.vertical_reference)
