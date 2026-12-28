"""Bounded RSD exports. Geographic outputs require declared/explicit CRS.
Plan rasters use flat-bottom or transducer-relative bathymetry.
"""
from dataclasses import dataclass
from pathlib import Path
import io, json, os, tempfile, zipfile
from xml.etree import ElementTree as ET
import numpy as np
from pyproj import CRS, Transformer
from .domain import Modality, AxisKind
from .readers.io import CancellationToken, report
from .ui.sidevu import side_of, display_counts, RAW3
from .ui.viewer import geometry, render_frame, levels
from .ui.palettes import palette

MAX_PIXELS=4_194_304
MAX_SAMPLES=60_000_000
KML='http://www.opengis.net/kml/2.2'

def metadata(p,**extra):
    return dict(source_sha256=p.source.sha256,stream=p.source.stream,modality=str(p.modality),
                amplitude_unit=p.amplitude_unit,compatibility_provisional=p.amplitude_unit==RAW3,**extra)

def _source(p,declared=None):
    c=p.coordinates
    if c is None: raise ValueError('No native coordinates.')
    if declared and c.crs and not CRS.from_user_input(declared).equals(CRS.from_user_input(c.crs)):
        raise ValueError('Explicit CRS conflicts with stored source CRS.')
    s=c.crs or declared
    if not s: raise ValueError('Source CRS unknown. Supply an explicitly verified source CRS.')
    crs=CRS.from_user_input(s)
    if not (crs.is_geographic or crs.is_projected) or len(crs.axis_info)!=2: raise ValueError('Horizontal 2D CRS required.')
    aliases={'m':'metre','meter':'metre','deg':'degree','degrees':'degree','ft':'foot'}
    unit=lambda u:aliases.get(u.lower(),u.lower())
    if any(unit(u)!=unit(a.unit_name) for u,a in zip((c.x_unit,c.y_unit),crs.axis_info)):
        raise ValueError('Coordinate units do not match source CRS.')
    v=c.horizontal_valid
    if crs.is_geographic and (np.any(abs(c.x[v])>180) or np.any(abs(c.y[v])>90)):
        raise ValueError('Coordinates outside geographic bounds.')
    return crs, 'stored' if c.crs else 'user supplied for export only'

def _xy(p,target,declared):
    s,origin=_source(p,declared); c=p.coordinates; v=c.horizontal_valid
    x=np.full(len(v),np.nan); y=x.copy()
    x[v],y[v]=Transformer.from_crs(s,target,always_xy=True,allow_ballpark=False).transform(c.x[v],c.y[v],errcheck=True)
    if not np.isfinite(x[v]).all() or not np.isfinite(y[v]).all(): raise ValueError('Invalid transformed coordinates.')
    return x,y,s,origin

def automatic_plan_crs(p,source_crs=None):
    """Use a known metric projection or the local WGS84 UTM zone."""
    source,_=_source(p,source_crs)
    if source.is_projected and all(abs(a.unit_conversion_factor-1)<1e-12 for a in source.axis_info):
        return source
    c=p.coordinates; valid=c.horizontal_valid
    if not valid.any(): raise ValueError('No valid positions to choose a plan projection.')
    lon,lat=Transformer.from_crs(source,'EPSG:4326',always_xy=True,allow_ballpark=False).transform(c.x[valid],c.y[valid],errcheck=True)
    lon,lat=np.asarray(lon),np.asarray(lat)
    if not np.isfinite(lon).all() or not np.isfinite(lat).all() or np.ptp(lon)>6 or np.ptp(lat)>8 or np.any((lat < -80)|(lat > 84)) or (np.min(lat)<0<np.max(lat)):
        raise ValueError('Track spans a region unsuitable for one automatic UTM projection.')
    zone=int(np.clip(np.floor((float(np.median(lon))+180)/6)+1,1,60))
    return CRS.from_epsg((32600 if float(np.median(lat))>=0 else 32700)+zone)

def _times(p):
    a=next((a for a in p.trace_axes if a.kind==AxisKind.ACQUISITION_TIME),None)
    if a is None: raise ValueError('Acquisition clock required.')
    return a.values.astype(float)*{'s':1,'ms':.001,'us':1e-6,'ns':1e-9}[a.unit]

def manual_depth(p,catalog,horizon_id=1,*,tolerance_ms=0.):
    q=catalog.profile
    if q.modality not in (Modality.TRADITIONAL,Modality.CLEARVU) or q.source.sha256!=p.source.sha256 or catalog.unit!='m':
        raise ValueError('Choose a picking from a downward channel of the same acquisition.')
    a,b=_times(p),_times(q); picks=catalog.project(horizon_id)[0]
    if tolerance_ms:
        from .readers.rsd_decode import match_times
        matched=match_times(a*1000,b*1000,tolerance_ms=tolerance_ms)
        out=np.full(len(a),np.nan)
        valid=matched>=0
        out[valid]=picks[matched[valid]]
        return out
    if isinstance(tolerance_ms,bool) or not np.isfinite(tolerance_ms) or tolerance_ms<0:
        raise ValueError('Time tolerance must be finite and nonnegative.')
    def unique(t):
        d={}
        for i,v in enumerate(t):
            if np.isfinite(v):d[v]=i if v not in d else None
        return d
    aa,bb=unique(a),unique(b); out=np.full(len(a),np.nan)
    for t,i in aa.items():
        j=bb.get(t)
        if i is not None and j is not None:out[i]=picks[j]
    return out

@dataclass(frozen=True)
class Plan:
    data: np.ndarray
    transform: object
    crs: CRS
    info: dict

def project_sidevu(p,*,target_crs,source_crs=None,source_crs_origin=None,resolution=.25,catalog=None,horizon_id=1,picking_tolerance_ms=0.,token=None,progress=None,max_pixels=MAX_PIXELS,depth_grid=None,processing=None):
    from rasterio.transform import from_origin
    token=token or CancellationToken();token.check()
    side=side_of(p); d=p.ping_depth
    if side is None or d is None: raise ValueError('SideVu channel with per-ping range required.')
    if processing is not None: processing.validate_profile(p)
    if not np.isfinite(resolution) or not .01<=resolution<=100 or not 1<=max_pixels<=MAX_PIXELS: raise ValueError('Invalid raster resolution or budget.')
    target=CRS.from_user_input(target_crs)
    if not target.is_projected or len(target.axis_info)!=2 or any(a.unit_conversion_factor!=1 for a in target.axis_info): raise ValueError('Target must be a projected metre CRS.')
    x,y,s,origin=_xy(p,target,source_crs); t=_times(p)
    H=d.bottom if catalog is None else manual_depth(p,catalog,horizon_id,tolerance_ms=picking_tolerance_ms)
    grid=None
    if depth_grid is not None:
        from .bathymetry import load_depth_grid
        if catalog is not None:
            raise ValueError("Choose either bathymetry or a picking.")
        grid=load_depth_grid(depth_grid,target,token)
    good=np.isfinite(x)&np.isfinite(y)&np.isfinite(t)
    ix=np.flatnonzero(good); ix=ix[np.argsort(t[ix],kind='stable')]; tt=t[ix]
    if len(ix)<2: raise ValueError('Insufficient GPS/time support.')
    # Course across a local 3-second window. Never bridge a longer gap.
    left=np.searchsorted(tt,t-1.5,'left'); right=np.searchsorted(tt,t+1.5,'right')-1
    a=ix[np.clip(left,0,len(ix)-1)]; b=ix[np.clip(right,0,len(ix)-1)]
    dx=x[b]-x[a];dy=y[b]-y[a];norm=np.hypot(dx,dy)
    ok=good&(right>left)&(t[b]>t[a])&(norm>=.5)&np.isfinite(d.start)&np.isfinite(d.end)
    if grid is None:
        ok &= np.isfinite(H)&(H>0)&(d.end>H)
    else:
        ok &= (d.end>d.start)&(d.counts>=2)
    jj=np.flatnonzero(ok)
    if not len(jj):raise ValueError('No pings with supported heading, range and bottom depth.')
    if int(d.counts[jj].sum())>MAX_SAMPLES: raise ValueError('Projection exceeds sample budget; export a smaller acquisition.')
    sign=1 if side=='Port' else -1
    ux=-dy[jj]/norm[jj]*sign;uy=dx[jj]/norm[jj]*sign
    rmax=d.end[jj] if grid is not None else np.sqrt((d.end[jj]-H[jj])*(d.end[jj]+H[jj]))
    if grid is not None and (np.ceil(rmax/resolution).sum()>MAX_SAMPLES or rmax.max()/resolution>1000000):
        raise ValueError("Bathymetry sampling exceeds budget. Increase pixel size.")
    xx=x[jj]; yy=y[jj]; ex=xx+ux*rmax;ey=yy+uy*rmax
    xmin=float(min(xx.min(),ex.min())); xmax=float(max(xx.max(),ex.max())); ymin=float(min(yy.min(),ey.min()));ymax=float(max(yy.max(),ey.max()))
    west=np.floor(xmin/resolution)*resolution; north=np.ceil(ymax/resolution)*resolution+resolution
    w=int(np.floor((xmax-west)/resolution))+1;h=int(np.floor((north-ymin)/resolution))+1
    if w*h>max_pixels:raise ValueError(f'Projection requires {w*h:,} pixels; increase pixel size.')
    sums=np.zeros(w*h,np.float64); counts=np.zeros(w*h,np.uint32)
    used=0; filtered=None; block_width=max(1,min(48,1000000//p.shape[0]))
    for k,j in enumerate(jj):
        if k%64==0:report(token,progress,k,len(jj))
        if processing is not None and processing.layers and k%block_width==0:
            token.check()
            columns=jj[k:k+block_width]
            native=display_counts(p,np.arange(p.shape[0])[:,None],columns)
            filtered=processing.evaluate(native,p.valid_mask[:,columns],records=p.record_ids[columns],profile=p,check=token.check)
        if grid is None:
            i=np.arange(d.counts[j]);r=np.linspace(d.start[j],d.end[j],len(i));v=(r>H[j])&p.valid_mask[i,j]
            i=i[v];r=r[v]; g=np.sqrt((r-H[j])*(r+H[j]))
        else:
            g=np.arange(.5*resolution,rmax[k],resolution)
            depth=grid.depth(xx[k]+ux[k]*g,yy[k]+uy[k]*g)
            r=np.hypot(g,depth)
            inside=(r>=d.start[j])&(r<=d.end[j])
            i=np.rint((r[inside]-d.start[j])/(d.end[j]-d.start[j])*(d.counts[j]-1)).astype(int)
            valid=p.valid_mask[i,j]
            i,g=i[valid],g[inside][valid]
        col=np.floor((xx[k]+ux[k]*g-west)/resolution).astype(int);row=np.floor((north-yy[k]-uy[k]*g)/resolution).astype(int)
        valid=(col>=0)&(col<w)&(row>=0)&(row<h); flat=row[valid]*w+col[valid]
        z=(filtered[i[valid],k%block_width] if filtered is not None else display_counts(p,i[valid],j).astype(float))
        finite=np.isfinite(z);flat=flat[finite];z=z[finite]
        used+=int(bool(len(z)))
        np.add.at(sums,flat,z);np.add.at(counts,flat,1)
    report(token,progress,len(jj),len(jj)); data=np.full(w*h,np.nan,np.float32);v=counts>0;data[v]=sums[v]/counts[v]
    if not v.any():raise ValueError('No valid bottom samples projected.')
    data=data.reshape(h,w);data.setflags(write=False)
    info=metadata(p,product='SideVu flat-bottom plan',source_crs=s.to_string(),source_crs_origin=source_crs_origin or origin,target_crs=target.to_string(),resolution_m=float(resolution),depth_method='recorded bottom' if catalog is None else f'P{horizon_id} exact unique clock match',depth_source=None if catalog is None else catalog.profile.source.stream,heading='local GPS course in target grid; 1.5 s each side',aggregation='mean of samples in pixel; no interpolation',pings_used=len(jj),pings_total=p.shape[1],occupied_pixels=int(v.sum()))
    info['processing']=processing.dump() if processing is not None else None
    if catalog is not None:
        info.update(depth_horizon_id=horizon_id,depth_horizon_name=catalog.get(horizon_id).name,
                    picking_time_tolerance_ms=float(picking_tolerance_ms))
        if picking_tolerance_ms:info['depth_method']=f'P{horizon_id} nearest unique clock match'
    info["pings_used"]=used
    if grid is not None:
        info.update(product="SideVu bathymetric plan",depth_method="positive depth below transducer (m)",
                    depth_source=grid.sha256, sampling="nearest depth cell and nearest native slant sample")
    return Plan(data,from_origin(west,north,resolution,resolution),target,info)

def rgba(data,palette_name='Grayscale',display_levels=None,*,inverse=False):
    v=np.isfinite(data); lo,hi=levels(data) if display_levels is None else display_levels
    if not np.isfinite([lo,hi]).all() or not lo<hi: raise ValueError('Invalid display levels.')
    idx=np.rint(np.clip((np.where(v,data,lo)-lo)/(hi-lo),0,1)*255).astype(np.uint8)
    out=np.zeros((*data.shape,4),np.uint8);out[:,:,:3]=palette(palette_name,inverse)[idx];out[~v,:3]=0;out[:,:,3]=v.astype(np.uint8)*255
    return out

def _png(data,info,palette_name,display_levels=None):
    from PIL import Image,PngImagePlugin
    b=io.BytesIO();m=PngImagePlugin.PngInfo();m.add_text('EchoDZPRO',json.dumps(info,ensure_ascii=True));Image.fromarray(rgba(data,palette_name,display_levels,inverse=info.get("palette_inverse",False))).save(b,format='PNG',pnginfo=m);return b.getvalue()

def _atomic(path,writer,token=None):
    token=token or CancellationToken();token.check();p=Path(path)
    if p.exists() or p.is_symlink():raise FileExistsError('Choose a new output filename; overwrite is disabled.')
    fd,tmp=tempfile.mkstemp(prefix='.echo-export-',suffix=p.suffix,dir=p.parent);os.close(fd)
    try:
        writer(Path(tmp));token.check();os.link(tmp,p) # atomic no-clobber publication on NTFS/POSIX
    finally:Path(tmp).unlink(missing_ok=True)
    return p

def export_profile_png(p,path,*,palette_name='Grayscale',display_levels=None,inverse=False,token=None,processing=None):
    g=geometry(p);f=render_frame(p,g,max_samples=2048,max_traces=2048,processing=processing,check=(token.check if token else None))
    data=f.data[::-1] if g.side else f.data
    info=metadata(p,product='unreferenced acoustic display PNG',x_label=g.x.label,y_label=g.y.label,rect=f.rect,reduced=f.reduced,palette=palette_name,palette_inverse=bool(inverse),orientation='acquisition up' if g.side else 'acquisition right; depth down')
    info['processing']=processing.dump() if processing is not None else None
    return _atomic(path,lambda q:q.write_bytes(_png(data,info,palette_name,display_levels)),token)

def export_pair_png(pair,path,*,palette_name='Grayscale',display_levels=None,inverse=False,token=None,processing=(None,None)):
    """Export the combined SideVu view, retaining unmatched pings as NoData."""
    token=token or CancellationToken(); token.check()
    f=pair.frame(max_samples=2048,max_traces=2048,processing=processing,check=token.check)
    if f is None: raise ValueError('No paired SideVu samples to export.')
    info=metadata(pair.port,product='unreferenced combined SideVu display PNG',
                  streams=[p.source.stream for p in pair.profiles],
                  x_label=pair.geometry.x.label,y_label=pair.geometry.y.label,rect=f.rect,
                  reduced=f.reduced,palette=palette_name,palette_inverse=bool(inverse),
                  orientation='port left; starboard right; acquisition up')
    info['compatibility_provisional']=any(p.amplitude_unit==RAW3 for p in pair.profiles)
    info['processing']=[stack.dump() if stack is not None else None for stack in processing]
    return _atomic(path,lambda q:q.write_bytes(_png(f.data[::-1],info,palette_name,display_levels)),token)

def combine_sidevu_plans(plans,*,max_pixels=MAX_PIXELS):
    """Combine two aligned plan rasters; overlap uses the mean of side means."""
    from rasterio.transform import from_origin
    if len(plans)!=2: raise ValueError('Both SideVu plans are required.')
    a,b=plans
    res=float(a.transform.a)
    if not a.crs.equals(b.crs) or res<=0 or not np.isclose(res,b.transform.a) or not np.isclose(a.transform.e,-res) or not np.isclose(b.transform.e,-res):
        raise ValueError('SideVu plans require a common projected grid.')
    west=min(a.transform.c,b.transform.c); north=max(a.transform.f,b.transform.f)
    offsets=[(int(round((north-p.transform.f)/res)),int(round((p.transform.c-west)/res))) for p in plans]
    for p,(row,col) in zip(plans,offsets):
        if not np.isclose(west+col*res,p.transform.c,rtol=0,atol=res*1e-6) or not np.isclose(north-row*res,p.transform.f,rtol=0,atol=res*1e-6):
            raise ValueError('SideVu grids are not aligned.')
    h=max(o[0]+p.data.shape[0] for p,o in zip(plans,offsets));w=max(o[1]+p.data.shape[1] for p,o in zip(plans,offsets))
    if h*w>max_pixels: raise ValueError(f'Combined projection requires {h*w:,} pixels; increase pixel size.')
    data=np.full((h,w),np.nan,np.float32)
    for p,(row,col) in zip(plans,offsets):
        dst=data[row:row+p.data.shape[0],col:col+p.data.shape[1]]; valid=np.isfinite(p.data); both=valid&np.isfinite(dst)
        dst[both]=(dst[both]+p.data[both])/2;dst[valid&~both]=p.data[valid&~both]
    data.setflags(write=False)
    info=dict(a.info,product='Combined SideVu plan',streams=[p.info['stream'] for p in plans],
              side_metadata=[p.info for p in plans],
              compatibility_provisional=any(p.info.get('compatibility_provisional',False) for p in plans),
              aggregation='mean within each side; equal side means in overlaps')
    return Plan(data,from_origin(west,north,res,res),a.crs,info)

def _kml():
    ET.register_namespace('',KML);root=ET.Element('{'+KML+'}kml');return root,ET.SubElement(root,'{'+KML+'}Document')
def _tag(parent,name,text=None):
    e=ET.SubElement(parent,'{'+KML+'}'+name);e.text=None if text is None else str(text);return e

def _zip(path,items):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for name,value in items.items():z.writestr(name,value)

def export_plan(plan,path,*,palette_name='Grayscale',inverse=False,token=None):
    import rasterio
    from rasterio.warp import calculate_default_transform,reproject,Resampling
    from rasterio.transform import array_bounds
    suffix=Path(path).suffix.lower(); info=dict(plan.info,palette=palette_name,palette_inverse=bool(inverse))
    def write(q):
        if suffix=='.png':q.write_bytes(_png(plan.data,info,palette_name))
        elif suffix in ('.tif','.tiff'):
            # Float32 display count mean; NaN and explicit GDAL mask, not RGB quantization.
            with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
                with rasterio.open(q,'w',driver='GTiff',width=plan.data.shape[1],height=plan.data.shape[0],count=1,dtype='float32',crs=plan.crs.to_wkt(),transform=plan.transform,nodata=np.nan,compress='deflate') as ds:
                    ds.write(plan.data,1);ds.write_mask(np.isfinite(plan.data).astype('uint8')*255);ds.update_tags(EchoDZPRO=json.dumps(info))
        elif suffix=='.kmz':
            h,w=plan.data.shape; bounds=array_bounds(h,w,plan.transform)
            tr,ww,hh=calculate_default_transform(plan.crs.to_wkt(),'EPSG:4326',w,h,*bounds)
            if ww*hh>MAX_PIXELS or min(ww,hh)<1:raise ValueError('KMZ reprojection exceeds raster budget.')
            west,south,east,north=array_bounds(hh,ww,tr)
            if not (-180<=west<east<=180 and -90<=south<north<=90 and east-west<180):raise ValueError('KMZ extent crosses geographic limits.')
            data=np.full((hh,ww),np.nan,np.float32)
            reproject(plan.data,data,src_transform=plan.transform,src_crs=plan.crs.to_wkt(),src_nodata=np.nan,dst_transform=tr,dst_crs='EPSG:4326',dst_nodata=np.nan,resampling=Resampling.nearest)
            root,doc=_kml();overlay=_tag(doc,'GroundOverlay');_tag(overlay,'name',info['product']);_tag(_tag(overlay,'Icon'),'href','plan.png');box=_tag(overlay,'LatLonBox')
            for k,v in [('north',north),('south',south),('east',east),('west',west)]:_tag(box,k,v)
            info.update(kmz_crs='EPSG:4326',kmz_bounds=[west,south,east,north],kmz_resampling='nearest')
            _zip(q,{'doc.kml':ET.tostring(root,encoding='utf-8',xml_declaration=True),'plan.png':_png(data,info,palette_name),'metadata.json':json.dumps(info)})
        else:raise ValueError('Use PNG, GeoTIFF or KMZ.')
    return _atomic(path,write,token)

def _segments(valid):
    ix=np.flatnonzero(valid)
    return [a for a in np.split(ix,np.flatnonzero(np.diff(ix)!=1)+1) if len(a)]

def export_track(p,path,*,source_crs=None,source_crs_origin=None,token=None):
    c=p.coordinates
    if c is None:raise ValueError('No coordinates.')
    suffix=Path(path).suffix.lower()
    if suffix=='.kmz':x,y,s,origin=_xy(p,'EPSG:4326',source_crs);outcrs=CRS.from_epsg(4326)
    elif suffix=='.zip':
        x,y=c.x,c.y; s,origin=_source(p,source_crs) if c.crs or source_crs else (None,'unknown; native coordinates only');outcrs=s
    else:raise ValueError('Use KMZ or ZIP (Shapefile bundle).')
    valid=np.isfinite(x)&np.isfinite(y); parts=_segments(valid)
    if p.modality in (Modality.SEISMICS,Modality.GPR):
        parts=[piece for ids in parts for piece in np.split(ids,np.flatnonzero(np.diff(p.record_ids[ids])!=1)+1)]
    if not parts:raise ValueError('No valid coordinates.')
    info=metadata(p,product='GPS track',source_crs=None if s is None else s.to_string(),source_crs_origin=source_crs_origin or origin,output_crs=None if outcrs is None else outcrs.to_string(),units=['deg','deg'] if suffix=='.kmz' else [c.x_unit,c.y_unit],missing_pings=int((~valid).sum()))
    def write(q):
        if suffix=='.kmz':
            root,doc=_kml();_tag(doc,'name','GPS track')
            for part in parts:
                # Split antimeridian jumps, never draw a false across-world segment.
                for ids in np.split(part,np.flatnonzero(abs(np.diff(x[part]))>180)+1):
                    pm=_tag(doc,'Placemark');_tag(pm,'name',f'Records {p.record_ids[ids[0]]}–{p.record_ids[ids[-1]]}');g=_tag(pm,'LineString' if len(ids)>1 else 'Point');_tag(g,'coordinates',' '.join(f'{x[i]:.12f},{y[i]:.12f}' for i in ids))
            _zip(q,{'doc.kml':ET.tostring(root,encoding='utf-8',xml_declaration=True),'metadata.json':json.dumps(info)})
        else:
            import shapefile
            items={}
            for name,typ in [('pings',shapefile.POINT),('track',shapefile.POLYLINE)]:
                buffers=[io.BytesIO() for _ in range(3)]
                with shapefile.Writer(shp=buffers[0],shx=buffers[1],dbf=buffers[2],shapeType=typ) as wr:
                    wr.field('record_id','C',size=24);wr.field('end_id','C',size=24)
                    if typ==shapefile.POINT:
                        for i in np.flatnonzero(valid):wr.point(float(x[i]),float(y[i]));wr.record(str(p.record_ids[i]),str(p.record_ids[i]))
                    else:
                        for ids in parts:
                            if len(ids)>1:wr.line([np.column_stack((x[ids],y[ids])).tolist()]);wr.record(str(p.record_ids[ids[0]]),str(p.record_ids[ids[-1]]))
                for ext,b in zip(('shp','shx','dbf'),buffers):items[f'{name}.{ext}']=b.getvalue()
                if outcrs is not None:items[f'{name}.prj']=outcrs.to_wkt(version='WKT1_ESRI')
                items[f'{name}.cpg']='UTF-8'
            items['metadata.json']=json.dumps(info);_zip(q,items)
    return _atomic(path,write,token)
