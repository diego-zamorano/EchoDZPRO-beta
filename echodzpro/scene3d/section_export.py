"""Transactional export of a sampled 3D section and explicit references."""
import csv
import json
import os
from pathlib import Path
import tempfile
import numpy as np
from .geometry import SceneError


def _validate_section(section):
    n=len(section.distance_m)
    if (n<2 or n>10000 or section.xy.shape!=(n,2) or section.z_m.shape!=(n,) or section.quality.shape!=(n,)
            or section.connected.shape!=(n-1,) or section.connected.dtype!=np.bool_
            or np.any(section.connected & ((section.quality[:-1]!=1)|(section.quality[1:]!=1)))
            or not np.isfinite(section.distance_m).all() or not np.isfinite(section.xy).all()
            or np.any(~np.isin(section.quality,(0,1,2)))
            or np.any((section.quality==1)!=np.isfinite(section.z_m))):
        raise SceneError('Invalid section values.')
    return n


def _install_new(temp,target):
    try:os.link(temp,target)
    except FileExistsError:raise
    except OSError:
        if os.name!='nt':raise
        os.rename(temp,target)
    else:temp.unlink()


def export_section(section,path,*,horizontal_reference,vertical_reference,provenance,check=None):
    for value in (horizontal_reference,vertical_reference,provenance):
        if not isinstance(value,str) or not value.strip() or len(value)>4096:
            raise SceneError('Section export requires bounded reference and provenance metadata.')
    target=Path(path)
    if target.suffix.lower()!='.csv':raise SceneError('Section export filename must end in .csv.')
    n=_validate_section(section)
    check=check or (lambda:None);check();temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='',prefix='.echodzpro-section-',
                                         suffix='.csv',dir=target.parent,delete=False) as stream:
            temp=Path(stream.name)
            metadata={'horizontal_reference':horizontal_reference.strip(),'vertical_reference':vertical_reference.strip(),
                      'provenance':provenance.strip(),'values':'piecewise linear on existing faces; not measured points',
                      'quality':{'0':'no coverage','1':'covered','2':'conflicting overlap'}}
            stream.write('# '+json.dumps(metadata,ensure_ascii=False,allow_nan=False)+'\n')
            writer=csv.writer(stream);writer.writerow(['distance_m','x_m','y_m','vertical_m','quality','continuous_to_next'])
            for i in range(n):
                if i%128==0:check()
                writer.writerow([f'{section.distance_m[i]:.17g}',f'{section.xy[i,0]:.17g}',f'{section.xy[i,1]:.17g}',
                                 f'{section.z_m[i]:.17g}' if section.quality[i]==1 else '',int(section.quality[i]),
                                 int(section.connected[i]) if i<n-1 else ''])
        # Atomic create avoids overwriting any acquisition or existing export.
        # Windows rename is non-replacing and works on volumes without hard links.
        check()
        _install_new(temp,target);temp=None
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    return target


def export_comparison(curves,path,*,horizontal_reference,check=None):
    """Export two individually referenced surfaces on an identical XY line."""
    if not isinstance(curves,(list,tuple)) or len(curves)!=2:
        raise SceneError('Exactly two section curves are required.')
    if not isinstance(horizontal_reference,str) or not horizontal_reference.strip() or len(horizontal_reference)>4096:
        raise SceneError('An explicit horizontal reference is required.')
    target=Path(path)
    if target.suffix.lower()!='.csv':raise SceneError('Section export filename must end in .csv.')
    for curve in curves:
        if not isinstance(curve,dict):raise SceneError('Invalid section curve.')
        for key in ('name','vertical_reference','provenance'):
            if not isinstance(curve.get(key),str) or not curve[key].strip() or len(curve[key])>4096:
                raise SceneError('Each curve needs bounded reference and provenance metadata.')
        if 'section' not in curve:raise SceneError('Each curve needs section values.')
        _validate_section(curve['section'])
    a,b=(curve['section'] for curve in curves)
    if not np.array_equal(a.xy,b.xy) or not np.array_equal(a.distance_m,b.distance_m):
        raise SceneError('Compared sections must use the same sampling line.')
    check=check or (lambda:None);check();temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='',prefix='.echodzpro-section-',
                                         suffix='.csv',dir=target.parent,delete=False) as stream:
            temp=Path(stream.name)
            metadata={'horizontal_reference':horizontal_reference.strip(),
                      'surfaces':[{key:curve[key].strip() for key in ('name','vertical_reference','provenance')} for curve in curves],
                      'values':'piecewise linear on existing faces; not measured points',
                      'quality':{'0':'no coverage','1':'covered','2':'conflicting overlap'}}
            stream.write('# '+json.dumps(metadata,ensure_ascii=False,allow_nan=False)+'\n')
            writer=csv.writer(stream);writer.writerow(['distance_m','x_m','y_m','surface_1_vertical_m','surface_1_quality',
                'surface_1_continuous_to_next','surface_2_vertical_m','surface_2_quality','surface_2_continuous_to_next'])
            for i in range(len(a.distance_m)):
                if i%128==0:check()
                row=[f'{a.distance_m[i]:.17g}',f'{a.xy[i,0]:.17g}',f'{a.xy[i,1]:.17g}']
                for section in (a,b):
                    row.extend([f'{section.z_m[i]:.17g}' if section.quality[i]==1 else '',int(section.quality[i]),
                                int(section.connected[i]) if i<len(section.connected) else ''])
                writer.writerow(row)
        check();_install_new(temp,target);temp=None
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    return target
