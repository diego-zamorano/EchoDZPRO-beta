"""Surface GPS waypoint, not inferred reflector position."""
from pathlib import Path
import io
import math
import zipfile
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


def waypoint_placemark(label,profile,j,crs,*,ground_sample=None,source_file=None):
    c=profile.coordinates
    if c is None or crs is None or not 0<=j<profile.shape[1] or not c.horizontal_valid[j]:raise ValueError("Waypoint requires valid coordinates and a known horizontal CRS.")
    lon,lat=Transformer.from_crs(crs,"EPSG:4326",always_xy=True).transform(float(c.x[j]),float(c.y[j]),errcheck=True)
    reference="GPS at acquisition surface; not reflector"
    if ground_sample is not None:
        lon,lat=bottom_position(profile,j,ground_sample,crs)
        reference="Estimated bottom target; flat bottom and course from nearby GPS; not surveyed"
    if not math.isfinite(lon) or not math.isfinite(lat) or abs(lon)>180 or abs(lat)>90:raise ValueError("Invalid geographic waypoint.")
    p = Element("Placemark")
    SubElement(p,"name").text=label
    data=SubElement(p,"ExtendedData")
    if source_file is not None:
        SubElement(SubElement(data,"Data",name="SourceFile"),"value").text=str(source_file)
    SubElement(SubElement(data,"Data",name="OriginalRecordID"),"value").text=str(int(profile.record_ids[j]))
    SubElement(SubElement(data,"Data",name="LocationReference"),"value").text=reference
    if ground_sample is not None:
        SubElement(SubElement(data,"Data",name="NativeSampleZeroBased"),"value").text=str(ground_sample)
        SubElement(SubElement(data,"Data",name="SourceStream"),"value").text=profile.source.stream
    pt=SubElement(p,"Point");SubElement(pt,"altitudeMode").text="clampToGround";SubElement(pt,"coordinates").text=f"{lon:.12f},{lat:.12f},0"
    return p


def write_waypoint(path,label,profile,j,crs,*,ground_sample=None):
    write_waypoints(path, (waypoint_placemark(label, profile, j, crs, ground_sample=ground_sample),))


def write_waypoints(path, placemarks):
    """Export located waypoints in geographic WGS 84."""
    from .exports import _atomic

    path = Path(path)
    points = tuple(placemarks)
    suffix = path.suffix.lower()
    if suffix not in (".kmz", ".zip", ".gpx"):
        raise ValueError("Choose KMZ, a Shapefile ZIP or GPX.")
    if not points:
        raise ValueError("No located waypoints to export.")

    def write(destination):
        if suffix == ".kmz":
            root = Element("kml", xmlns="http://www.opengis.net/kml/2.2")
            SubElement(root, "Document").extend(points)
            with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("doc.kml", tostring(root, encoding="utf-8", xml_declaration=True))
        elif suffix == ".gpx":
            root = Element("gpx", xmlns="http://www.topografix.com/GPX/1/1",
                           version="1.1", creator="EchoDZPRO")
            for name, lon, lat, metadata in _waypoint_rows(points):
                point = SubElement(root, "wpt", lon=lon, lat=lat)
                SubElement(point, "name").text = name
                SubElement(point, "desc").text = "\n".join(f"{key}={value}" for key, value in metadata.items())
            destination.write_bytes(tostring(root, encoding="utf-8", xml_declaration=True))
        else:
            _write_shapefile(destination, points)

    return _atomic(path, write)


def _waypoint_rows(placemarks):
    for point in placemarks:
        lon, lat, _ = point.findtext("Point/coordinates").split(",")
        metadata = {item.attrib["name"]: item.findtext("value")
                    for item in point.findall("ExtendedData/Data")}
        yield point.findtext("name", ""), lon, lat, metadata


def _write_shapefile(destination, placemarks):
    import shapefile
    from pyproj import CRS

    buffers = [io.BytesIO() for _ in range(3)]
    with shapefile.Writer(shp=buffers[0], shx=buffers[1], dbf=buffers[2],
                          shapeType=shapefile.POINT, encoding="utf-8") as writer:
        writer.field("name", "C", size=254)
        writer.field("record_id", "C", size=32)
        writer.field("reference", "C", size=100)
        writer.field("sample_idx", "C", size=32)
        writer.field("stream", "C", size=100)
        writer.field("source", "C", size=254)
        for name, lon, lat, metadata in _waypoint_rows(placemarks):
            if len(name.encode("utf-8")) > 254:
                raise ValueError("Waypoint name is too long for Shapefile. Use KMZ or GPX.")
            writer.point(float(lon), float(lat))
            writer.record(name, metadata.get("OriginalRecordID", ""),
                          metadata.get("LocationReference", ""),
                          metadata.get("NativeSampleZeroBased", ""),
                          metadata.get("SourceStream", ""), metadata.get("SourceFile", ""))
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for extension, buffer in zip(("shp", "shx", "dbf"), buffers, strict=True):
            archive.writestr("waypoints." + extension, buffer.getvalue())
        archive.writestr("waypoints.cpg", "UTF-8")
        archive.writestr("waypoints.prj", CRS.from_epsg(4326).to_wkt(version="WKT1_ESRI"))
