"""Surface GPS waypoint, not inferred reflector position."""
from pathlib import Path
import math,zipfile,tempfile,os
from xml.etree.ElementTree import Element,SubElement,tostring
from pyproj import Transformer

def bottom_position(profile,j,sample,crs):
    """Estimated flat-bottom target from native slant range and local GPS course."""
    from .measurements import endpoint, _local, _ground
    from pyproj import CRS
    c=profile.coordinates
    if (str(profile.modality)!="SideVu" or not crs or c is None or
            c.x_unit!="deg" or c.y_unit!="deg"):
        raise ValueError("A geographic SideVu track with a known CRS is required.")
    fix=endpoint(profile,j,sample)
    xy,valid,_=_local(profile,j,crs)
    east,north=_ground(profile,j,fix.range_m,xy,valid)
    geod=CRS.from_user_input(crs).get_geod()
    lon,lat,_=geod.fwd(float(c.x[j]),float(c.y[j]),math.degrees(math.atan2(east,north)),
                       math.hypot(east,north))
    return Transformer.from_crs(crs,"EPSG:4326",always_xy=True).transform(lon,lat,errcheck=True)


def write_waypoint(path,label,profile,j,crs,*,ground_sample=None):
    c=profile.coordinates
    if c is None or crs is None or not 0<=j<profile.shape[1] or not c.horizontal_valid[j]:raise ValueError("Waypoint requires valid coordinates and a known horizontal CRS.")
    lon,lat=Transformer.from_crs(crs,"EPSG:4326",always_xy=True).transform(float(c.x[j]),float(c.y[j]),errcheck=True)
    reference="GPS at acquisition surface; not reflector"
    if ground_sample is not None:
        lon,lat=bottom_position(profile,j,ground_sample,crs)
        reference="Estimated bottom target; flat bottom and course from nearby GPS; not surveyed"
    if not math.isfinite(lon) or not math.isfinite(lat) or abs(lon)>180 or abs(lat)>90:raise ValueError("Invalid geographic waypoint.")
    path=Path(path)
    if path.suffix.lower()!=".kmz":raise ValueError("Use KMZ extension.")
    root=Element("kml",xmlns="http://www.opengis.net/kml/2.2");p=SubElement(root,"Placemark")
    SubElement(p,"name").text=label
    data=SubElement(p,"ExtendedData")
    SubElement(SubElement(data,"Data",name="OriginalRecordID"),"value").text=str(int(profile.record_ids[j]))
    SubElement(SubElement(data,"Data",name="LocationReference"),"value").text=reference
    if ground_sample is not None:
        SubElement(SubElement(data,"Data",name="NativeSampleZeroBased"),"value").text=str(ground_sample)
        SubElement(SubElement(data,"Data",name="SourceStream"),"value").text=profile.source.stream
    pt=SubElement(p,"Point");SubElement(pt,"altitudeMode").text="clampToGround";SubElement(pt,"coordinates").text=f"{lon:.12f},{lat:.12f},0"
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:tmp=Path(f.name)
        with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED) as z:z.writestr("doc.kml",tostring(root,encoding="utf-8",xml_declaration=True))
        os.replace(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
