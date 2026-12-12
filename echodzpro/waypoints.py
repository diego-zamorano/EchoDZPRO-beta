"""Surface GPS waypoint, not inferred reflector position."""
from pathlib import Path
import math,zipfile,tempfile,os
from xml.etree.ElementTree import Element,SubElement,tostring
from pyproj import Transformer

def write_waypoint(path,label,profile,j,crs):
    c=profile.coordinates
    if c is None or crs is None or not 0<=j<profile.shape[1] or not c.horizontal_valid[j]:raise ValueError("Waypoint requires valid coordinates and a known horizontal CRS.")
    lon,lat=Transformer.from_crs(crs,"EPSG:4326",always_xy=True).transform(float(c.x[j]),float(c.y[j]),errcheck=True)
    if not math.isfinite(lon) or not math.isfinite(lat) or abs(lon)>180 or abs(lat)>90:raise ValueError("Invalid geographic waypoint.")
    path=Path(path)
    if path.suffix.lower()!=".kmz":raise ValueError("Use KMZ extension.")
    root=Element("kml",xmlns="http://www.opengis.net/kml/2.2");p=SubElement(root,"Placemark")
    SubElement(p,"name").text=label
    data=SubElement(p,"ExtendedData")
    SubElement(SubElement(data,"Data",name="OriginalRecordID"),"value").text=str(int(profile.record_ids[j]))
    SubElement(SubElement(data,"Data",name="LocationReference"),"value").text="GPS at acquisition surface; not reflector"
    pt=SubElement(p,"Point");SubElement(pt,"altitudeMode").text="clampToGround";SubElement(pt,"coordinates").text=f"{lon:.12f},{lat:.12f},0"
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:tmp=Path(f.name)
        with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED) as z:z.writestr("doc.kml",tostring(root,encoding="utf-8",xml_declaration=True))
        os.replace(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
