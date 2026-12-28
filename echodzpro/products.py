"""Native seismic images and explicit, trace-keyed interpretation products."""
import csv
import io
import json
from pathlib import Path
import tempfile
import zipfile
from xml.etree import ElementTree as ET

import numpy as np
from .domain import Modality, AxisKind
from .exports import _atomic, _source, _xy, _kml, _tag, metadata, rgba
from .readers.io import CancellationToken
from .segy_export import blocks,sampling


def section_png(p,path,*,palette,levels,inverse=False,reverse=False,stack=None,token=None,progress=None):
    """One pixel per native sample. No dependence on the active viewport."""
    from PIL import Image,PngImagePlugin
    token=token or CancellationToken()
    origin,dt=sampling(p)
    ns,nt=p.shape
    if Path(path).suffix.lower()!=".png":raise ValueError("Use .png.")
    info=metadata(p,product="Native seismic section",filtered=stack is not None,
                  x="trace position (0-based)",y="TWT (ms)",t0_ms=origin,dt_us=dt,
                  records=p.record_ids.tolist(),palette=palette,levels=list(map(float,levels)),
                  inverse=bool(inverse),reverse_polarity=bool(reverse),nodata="transparent",
                  filters=[] if stack is None else [str(l.operation) for l in stack.layers if l.visible])
    def write(q):
        import mmap
        with tempfile.TemporaryFile(dir=q.parent) as temp:
            temp.truncate(ns*nt*4)
            with mmap.mmap(temp.fileno(),ns*nt*4) as mapping:
                pixels=np.ndarray((ns,nt,4),np.uint8,buffer=mapping)
                for start,y in blocks(p,stack,token):
                    pixels[:,start:start+y.shape[1]]=rgba(-y if reverse else y,palette,levels,inverse=inverse)
                    if progress:progress(start+y.shape[1],nt)
                token.check()
                fields=PngImagePlugin.PngInfo()
                fields.add_text("EchoDZPRO",json.dumps(info,allow_nan=False))
                with Image.fromarray(pixels) as image:
                    image.save(q,format="PNG",pnginfo=fields)
                del pixels
    return _atomic(path,write,token)


FIELDS=("record_id","kind","label","value","unit","provenance","error","x","y","x_unit",
        "y_unit","source","stream","source_crs","crs_origin","group","vertex")


def interpretation_rows(p,catalog,marks,source_crs,origin,token,pair=None,*,geographic=False,selection=None):
    from .ui.viewer import geometry
    from .ui.map_model import trace_at_cursor
    from .waypoints import bottom_position
    from pyproj import Transformer
    from .ui.qt_annotations import native_ground
    from types import SimpleNamespace
    g=pair.geometry if pair is not None else geometry(p)
    cache={}
    def location(profile,j):
        if profile.coordinates is None:return None,None,"","",""
        if profile not in cache:
            c=profile.coordinates
            crs=_source(profile,source_crs)[0].to_string() if source_crs or c.crs else ""
            cache[profile]=(_xy(profile,"EPSG:4326",source_crs)[:2]+("deg","deg","EPSG:4326")
                            if geographic else (c.x,c.y,c.x_unit,c.y_unit,crs))
        x,y,xu,yu,crs=cache[profile]
        if not profile.coordinates.horizontal_valid[j]:return None,None,xu,yu,crs
        return float(x[j]),float(y[j]),xu,yu,crs
    def row(profile,j,kind,label,value,unit,prov="",error=None,group=0,vertex=0,position=None):
        token.check()
        x,y,xu,yu,crs=location(profile,j) if position is None else position
        return (int(profile.record_ids[j]),kind,label,value,unit,prov,error,x,y,xu,yu,
                profile.source.sha256,profile.source.stream,crs,origin or "",group,vertex)
    if catalog is not None:
        for h in catalog.horizons:
            if selection is not None and h.id!=selection[0]:continue
            values,prov,errors=catalog.project(h.id,p)
            for j in range(len(values)) if selection is None else selection[1]:
                j=int(j)
                v=values[j]
                good=np.isfinite(v)
                yield row(p,j,"horizon",f"P{h.id} {h.name}",float(v) if good else None,
                          catalog.unit,str(prov[j]) if good else "",
                          float(errors[j]) if np.isfinite(errors[j]) else None,h.id)
    if selection is not None:return
    if p.ping_depth is not None:
        for j,value in enumerate(p.ping_depth.bottom):
            yield row(p,j,"bottom","Recorded bottom",float(value) if np.isfinite(value) else None,"m","instrument")
    for group,mark in enumerate(marks,1):
        for vertex,point in enumerate(mark.points,1):
            ref=trace_at_cursor(g,*point,pair,p)
            if ref is None:raise ValueError("Annotation outside the native trace range.")
            profile,j=ref
            if pair is not None and profile is not p:continue
            position=None
            if mark.kind=="ground":
                sample=native_ground(SimpleNamespace(pair=pair,display_geometry=g),profile,j,point)
                lon,lat=bottom_position(profile,j,sample,source_crs)
                crs="EPSG:4326" if geographic else source_crs
                x,y=Transformer.from_crs(4326,crs,always_xy=True).transform(lon,lat,errcheck=True)
                position=x,y,"deg","deg",crs
            axis=g.x if g.side else g.y
            unit=axis.label.rsplit("(",1)[-1].rstrip(")") if "(" in axis.label else "index"
            value=float(point[0] if g.side else point[1])
            yield row(profile,j,mark.kind,mark.label,value,unit,
                      "flat bed estimate" if position else "display",group=group,vertex=vertex,position=position)



def _rsd_kmz(q, p, catalog, rows, info, token):
    """One KML object per RSD series; retain every original row in CSV.

    Missing samples and antimeridian crossings split lines. Isolated points
    remain in the CSV, rather than creating thousands of map pins.
    """
    root,doc=_kml()
    positions={int(record):i for i,record in enumerate(p.record_ids)}
    colors={} if catalog is None else {h.id:h.color for h in catalog.horizons}
    groups={}; run=[]; active=None; previous=None
    exported=omitted=isolated=segments=visible_points=0

    def geometry_for(key,label):
        if key in groups:return groups[key]
        kind,group=key
        rgb=colors.get(group,'#00B9D6') if kind=='horizon' else '#FF8C00'
        if not isinstance(rgb,str) or len(rgb)!=7 or not rgb.startswith('#'):
            rgb='#00B9D6'
        style_id=('horizon-'+str(group)) if kind=='horizon' else 'recorded-bottom'
        style=_tag(doc,'Style');style.set('id',style_id)
        line=_tag(style,'LineStyle');_tag(line,'color','ff'+rgb[5:7]+rgb[3:5]+rgb[1:3]);_tag(line,'width','3')
        _tag(_tag(style,'LabelStyle'),'scale','0')
        mark=_tag(doc,'Placemark');_tag(mark,'name',label);_tag(mark,'styleUrl','#'+style_id)
        multi=_tag(mark,'MultiGeometry');groups[key]=multi
        return multi

    def flush():
        nonlocal run,isolated,segments,visible_points
        if len(run)==1:isolated+=1
        elif len(run)>1:
            token.check()
            line=_tag(geometry_for(active[0],active[1]),'LineString')
            _tag(line,'tessellate','1');_tag(line,'altitudeMode','clampToGround')
            _tag(line,'coordinates',' '.join(f'{lon:.12f},{lat:.12f}' for lon,lat in run))
            segments+=1;visible_points+=len(run)
        run=[]

    with zipfile.ZipFile(q,'w',zipfile.ZIP_DEFLATED,allowZip64=True) as z:
        with z.open('interpretation.csv','w') as raw:
            with io.TextIOWrapper(raw,encoding='utf-8',newline='',write_through=True) as text:
                writer=csv.writer(text);writer.writerow(FIELDS)
                for r in rows():
                    token.check();writer.writerow(r)
                    kind=r[1];valid=r[3] is not None and r[7] is not None and r[8] is not None
                    if valid:exported+=1
                    else:omitted+=1
                    if kind in ('horizon','bottom'):
                        key=(kind,r[15]);label=r[2]
                        current=(key,label)
                        position=positions.get(int(r[0]))
                        if active!=current:
                            flush();active=current;previous=None
                        if not valid or position is None:
                            flush();previous=None;continue
                        lon,lat=float(r[7]),float(r[8])
                        if previous is not None and (position!=previous[0]+1 or abs(lon-previous[1])>180):
                            flush()
                        run.append((lon,lat));previous=(position,lon)
                        continue
                    flush();active=None;previous=None
                    if not valid:continue
                    mark=_tag(doc,'Placemark');_tag(mark,'name',r[2])
                    extra=_tag(mark,'ExtendedData')
                    for k,v in zip(FIELDS,r):
                        if v is not None:
                            item=_tag(extra,'Data');item.set('name',k);_tag(item,'value',v)
                    _tag(_tag(mark,'Point'),'coordinates',f'{r[7]:.12f},{r[8]:.12f}')
                flush()
        if not exported:raise ValueError('No exportable observations in this view.')
        info.update(exported=exported,omitted=omitted,displayed_track_points=visible_points,
                    track_segments=segments,isolated_track_points=isolated,
                    kml_display='RSD horizons and recorded bottom as ground-clamped lines; isolated points only in CSV',
                    full_interpretation='interpretation.csv (WGS 84 coordinates)')
        token.check()
        z.writestr('doc.kml',ET.tostring(root,encoding='utf-8',xml_declaration=True))
        z.writestr('metadata.json',json.dumps(info))


def export_interpretation(p,path,*,catalog=None,marks=(),pair=None,source_crs=None,
                          crs_origin=None,token=None,horizon_id=None,percent=100.):
    token=token or CancellationToken()
    suffix=Path(path).suffix.lower()
    if horizon_id is not None:
        if catalog is None or not .1<=percent<=100:
            raise ValueError("Choose a horizon and 0.1 to 100 percent.")
        if suffix not in (".txt",".zip",".kmz"):
            raise ValueError("Choose TXT, KMZ or Shapefile ZIP.")
    elif suffix not in (".zip",".kmz",".csv",".mat"):raise ValueError("Unknown interpretation format.")
    c=p.coordinates
    crs=None
    if c and (source_crs or c.crs):
        crs,how=_source(p,source_crs)
        crs_origin=crs_origin or how
        source_crs=crs.to_string()
    if suffix in (".zip",".kmz",".txt") and crs is None:
        raise ValueError("Geographic products require a verified CRS.")
    info=metadata(p,product="Interpretation",source_crs=source_crs,crs_origin=crs_origin,
                  output_crs="EPSG:4326" if suffix==".kmz" else source_crs,
                  missing="Blank CSV fields or NaN. GIS omits points without locations or picks.",
                  vertical="Depth relative to acoustic origin. TWT in ms. SideVu signed slant range.")
    radar = p.modality in (Modality.GPR, Modality.AIRBORNE)
    if radar:
        from .radar_products import radar_reference
        info.update(radar_reference(p))
    if horizon_id is not None:
        horizon=catalog.get(horizon_id)
        info.update(horizon=horizon.name,color=horizon.color,percent=percent,unit=catalog.unit)

    def rows():
        if horizon_id is not None:
            values=catalog.project(horizon_id,p)[0]
            eligible=np.flatnonzero(np.isfinite(values) & p.coordinates.horizontal_valid)
            if not len(eligible):
                raise ValueError("No picks with valid coordinates on this horizon.")
            count=max(1,int(np.floor(len(eligible)*percent/100+.5)))
            indices=np.linspace(0,len(eligible)-1,count).round().astype(int)
            if count==1:indices[0]=len(eligible)//2
            info.update(eligible=len(eligible),missing_location=int(np.isfinite(values).sum()-len(eligible)))
            yield from interpretation_rows(p,catalog,(),source_crs,crs_origin,token,
                geographic=suffix==".kmz",selection=(horizon_id,eligible[indices]))
            return
        yield from interpretation_rows(p,catalog,marks,source_crs,crs_origin,token,pair,
                                       geographic=suffix==".kmz")
    def write(q):
        from .rsd_crs import is_rsd
        if suffix==".kmz" and horizon_id is None and is_rsd(p):
            return _rsd_kmz(q,p,catalog,rows,info,token)
        count=0
        if suffix==".txt":
            with q.open("w",encoding="utf8",newline="") as f:
                z={"ns":"Instrument_TWT_ns","ms":"TWT_ms","m":"Depth_m"}[catalog.unit]
                if catalog.unit=="ns":
                    f.write(f"# source_sha256={p.source.sha256} stream={p.source.stream} dt_ns={info['dt_ns']} percent={percent}\n")
                f.write(f"# X\tY\t{z}  CRS={source_crs}  P{horizon_id}\n")
                for row in rows():
                    f.write(f"{row[7]}\t{row[8]}\t{row[3]}\n")
                    count+=1
        elif suffix==".csv":
            with q.open("w",encoding="utf-8-sig",newline="") as f:
                writer=csv.writer(f)
                extra=("vertical","t0_ns","dt_ns") if radar else ()
                writer.writerow(FIELDS+extra)
                for r in rows():
                    writer.writerow(r+tuple(info[k] for k in extra))
                    count+=1
        elif suffix==".mat":
            from scipy.io import savemat
            columns={k:[] for k in FIELDS}
            for r in rows():
                for k,v in zip(FIELDS,r):columns[k].append(v if v is not None else np.nan)
                count+=1
            content={k:np.asarray(v,dtype=object if v and isinstance(v[0],str) else None)
                     for k,v in columns.items()}
            savemat(str(q),{"interpretation":content,"metadata_json":json.dumps(info)},
                    appendmat=False,oned_as="column",do_compression=True)
        else:
            import shapefile
            if suffix==".zip":
                buffers=[io.BytesIO() for _ in range(3)]
                wr=shapefile.Writer(shp=buffers[0],shx=buffers[1],dbf=buffers[2],
                                    shapeType=shapefile.POINT,encoding="utf-8")
                for key in ("record_id","kind","label","unit","provenance","stream"):
                    wr.field(key,"C",size=254 if key=="label" else 65)
                for key in ("value","error"):wr.field(key,"F",size=24,decimal=10)
                for key in ("group","vertex"):wr.field(key,"N",size=10)
            else:
                root,doc=_kml()
            omitted=0
            for r in rows():
                if r[3] is None or r[7] is None:
                    omitted+=1
                    continue
                if suffix==".zip":
                    if len(r[2].encode("utf8"))>254:raise ValueError("Label too long for DBF. Use CSV or MAT.")
                    wr.point(r[7],r[8])
                    wr.record(str(r[0]),r[1],r[2],r[4],r[5],r[12],r[3],r[6],r[15],r[16])
                else:
                    pm=_tag(doc,"Placemark")
                    _tag(pm,"name",r[2])
                    extra=_tag(pm,"ExtendedData")
                    for k,v in zip(FIELDS,r):
                        if v is not None:
                            item=_tag(extra,"Data")
                            item.set("name",k)
                            _tag(item,"value",v)
                    _tag(_tag(pm,"Point"),"coordinates",f"{r[7]:.12f},{r[8]:.12f}")
                count+=1
            info.update(exported=count,omitted=omitted)
            with zipfile.ZipFile(q,"w",zipfile.ZIP_DEFLATED) as z:
                if suffix==".zip":
                    wr.close()
                    for ext,b in zip(("shp","shx","dbf"),buffers):z.writestr("points."+ext,b.getvalue())
                    z.writestr("points.cpg","UTF-8")
                    z.writestr("points.prj",crs.to_wkt(version="WKT1_ESRI"))
                else:z.writestr("doc.kml",ET.tostring(root,encoding="utf-8",xml_declaration=True))
                z.writestr("metadata.json",json.dumps(info))
        if not count:raise ValueError("No exportable observations in this view.")
    return _atomic(path,write,token)
