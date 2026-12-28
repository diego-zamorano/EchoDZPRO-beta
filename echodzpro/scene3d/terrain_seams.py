"""Join only exactly aligned, valid neighbouring display-raster borders."""
import numpy as np


def connect_tile_borders(entries, *, check=None):
    """Return cross-tile faces and count of incompatible adjacent boundaries.

    Each entry is ``(tile, extract, mesh, vertex_offset)``. Only same-resolution
    neighbours whose extracted border grids align exactly are connected. A
    cell is formed only when all four corner elevations are valid. No new
    vertices, resampling, interpolation across NoData, or datum changes occur.
    """
    check=check or (lambda:None)
    lookup={}
    for item in entries:
        tile=item[0];key=(tile.south,tile.west)
        lookup.setdefault(key,[]).append(item)
    faces=[];unjoined=0
    def close(a,b):return abs(float(a)-float(b))<=1e-9
    def aligned(first,second,direction):
        tile,extract,mesh,_=first
        other,other_extract,other_mesh,_=second
        h,w=mesh.shape;oh,ow=other_mesh.shape
        left,bottom,right,top=extract.bounds
        ol,ob,orr,ot=other_extract.bounds
        if tile.resolution_m!=other.resolution_m:return False
        if direction=='east':
            return h==oh and close(right,ol) and close(bottom,ob) and close(top,ot)
        return w==ow and close(top,ob) and close(left,ol) and close(right,orr)
    for index,(tile,extract,mesh,offset) in enumerate(entries):
        if index%64==0:check()
        h,w=mesh.shape
        for direction,key in (('east',(tile.south,tile.west+1)),('north',(tile.south+1,tile.west))):
            neighbours=lookup.get(key,())
            if not neighbours:continue
            if len(lookup[(tile.south,tile.west)])!=1 or len(neighbours)!=1:
                unjoined+=1;continue
            other,other_extract,other_mesh,other_offset=neighbours[0]
            oh,ow=other_mesh.shape
            if direction=='east':
                compatible=aligned(entries[index],neighbours[0],direction)
                if not compatible:unjoined+=1;continue
                a=offset+np.arange(h,dtype=np.int64)*w+w-1
                b=other_offset+np.arange(oh,dtype=np.int64)*ow
                good=(np.isfinite(mesh.vertices[a-offset]).all(axis=1)&
                      np.isfinite(other_mesh.vertices[b-other_offset]).all(axis=1))
            else:
                compatible=aligned(entries[index],neighbours[0],direction)
                if not compatible:unjoined+=1;continue
                # The south tile's top row and north tile's bottom row.
                a=offset+np.arange(w,dtype=np.int64)
                b=other_offset+(oh-1)*ow+np.arange(ow,dtype=np.int64)
                good=(np.isfinite(mesh.vertices[a-offset]).all(axis=1)&
                      np.isfinite(other_mesh.vertices[b-other_offset]).all(axis=1))
            idx=np.flatnonzero(good[:-1]&good[1:])
            if not len(idx):unjoined+=1;continue
            # Match the upward winding used by the regular DEM mesh.
            faces.append(np.column_stack((a[idx],a[idx+1],b[idx])))
            faces.append(np.column_stack((a[idx+1],b[idx+1],b[idx])))
        # A four-tile junction is not covered by either pairwise border strip.
        # Fill its centre only when all four grids and all four corners support it.
        keys=((tile.south,tile.west),(tile.south,tile.west+1),
              (tile.south+1,tile.west),(tile.south+1,tile.west+1))
        if any(len(lookup.get(key,()))!=1 for key in keys):continue
        sw,se,nw,ne=(lookup[key][0] for key in keys)
        if not (aligned(sw,se,'east') and aligned(nw,ne,'east') and
                aligned(sw,nw,'north') and aligned(se,ne,'north')):continue
        def corner(entry,row,col):
            _,_,m,off=entry;mh,mw=m.shape
            local=(0 if row=='top' else mh-1)*mw+(0 if col=='left' else mw-1)
            return int(off+local),bool(np.isfinite(m.vertices[local]).all())
        points=(corner(sw,'top','right'),corner(se,'top','left'),
                corner(nw,'bottom','right'),corner(ne,'bottom','left'))
        if all(valid for _,valid in points):
            a,b,c,d=(value for value,_ in points)
            faces.append(np.array([[a,b,c],[b,d,c]],dtype=np.int64))
    check()
    return (np.concatenate(faces) if faces else np.empty((0,3),dtype=np.int64)),unjoined
