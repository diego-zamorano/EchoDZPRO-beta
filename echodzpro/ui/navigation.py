"""Position slider along the acquisition direction, independent of Qt."""
import math

SLIDER_MAX = 1000

def slider_state(geometry, ranges):
    """Return normalized position and whether there is room to pan."""
    i = int(geometry.side)
    lo, hi = (geometry.y if i else geometry.x).bounds
    a, b = ranges[i]
    span = hi-lo-(b-a)
    if span <= (hi-lo)*1e-10:
        return 0, False
    return max(0,min(SLIDER_MAX, round((a-lo)/span*SLIDER_MAX))), True

def slider_range(geometry, ranges, position):
    """Move longitudinal range without changing its span or transverse axis."""
    if type(position) is not int or not 0 <= position <= SLIDER_MAX:
        raise ValueError("Invalid slider position.")
    i = int(geometry.side)
    lo, hi = (geometry.y if i else geometry.x).bounds
    a, b = ranges[i]
    width = min(hi-lo,b-a)
    if not math.isfinite(width) or width <= 0:
        raise ValueError("Invalid viewport.")
    start = lo+(hi-lo-width)*position/SLIDER_MAX
    result = [tuple(r) for r in ranges]
    result[i] = (start,start+width)
    return tuple(result)
