"""Project-level interpretation of Garmin longitude/latitude, not source metadata."""
from pyproj import CRS

DEFAULT_RSD_CRS = "EPSG:4326"

def is_rsd(profile):
    return profile.source.stream.startswith("rsd:")

def validate_rsd_crs(value):
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value)>256:
        raise ValueError("Enter a 2D geographic CRS (e.g. EPSG:4326).")
    try:
        crs=CRS.from_user_input(value)
    except Exception as exc:
        raise ValueError("Invalid geographic CRS.") from exc
    if not crs.is_geographic or len(crs.axis_info)!=2 or any(
            abs(a.unit_conversion_factor-0.017453292519943295)>1e-12 for a in crs.axis_info):
        raise ValueError("RSD requires a horizontal 2D geographic CRS in degrees.")
    result=crs.to_string()
    if len(result)>256:
        raise ValueError("Use a short geographic CRS authority code.")
    return result

def effective_rsd_crs(profile, project):
    if profile.coordinates is None:
        return None
    if profile.coordinates.crs is not None:
        return profile.coordinates.crs
    return project.rsd_crs if is_rsd(profile) and project is not None and profile.coordinates.x_unit==profile.coordinates.y_unit=="deg" else None

def crs_options(current=DEFAULT_RSD_CRS):
    """Friendly geographic datum choices, including previously saved custom CRS."""
    codes=("EPSG:4326","EPSG:4248","EPSG:4224","EPSG:4618","EPSG:4674",
           "EPSG:4269","EPSG:4267","EPSG:4258","EPSG:4230","EPSG:4283",
           "EPSG:7844","EPSG:4277","EPSG:4167","EPSG:4170")
    options=[(f"{CRS.from_user_input(c).name} ({c})",c) for c in codes]
    if current is not None and current not in codes:
        options.append((f"{CRS.from_user_input(current).name} ({current})",current))
    options.append(("Unknown / unassigned",None))
    return tuple(options)
