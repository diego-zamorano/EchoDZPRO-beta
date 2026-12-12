"""Bounded immutable display annotations, independent of acoustic data."""
from dataclasses import dataclass
import math,re
MAX_POINTS=100000
MAX_ITEMS=2000

@dataclass(frozen=True)
class Mark:
    kind:str
    color:str
    points:tuple
    label:str=""
    def __post_init__(self):
        if self.kind not in ("brush","poi","waypoint","ground") or not re.fullmatch(r"#[0-9a-fA-F]{6}",self.color):raise ValueError("Invalid annotation.")
        if not isinstance(self.label,str) or len(self.label)>128:raise ValueError("Invalid annotation label.")
        if not isinstance(self.points,tuple) or not 1<=len(self.points)<=4096 or (self.kind!="brush" and len(self.points)!=1):raise ValueError("Invalid annotation points.")
        if any(not isinstance(p,tuple) or len(p)!=2 or any(type(v) not in (float,int) or not math.isfinite(v) for v in p) for p in self.points):raise ValueError("Nonfinite annotation point.")
    def dump(self):return {"kind":self.kind,"color":self.color,"points":[list(p) for p in self.points],"label":self.label}
    @classmethod
    def load(cls,obj):
        if not isinstance(obj,dict) or set(obj)!={"kind","color","points","label"}:raise ValueError("Invalid mark fields.")
        return cls(obj["kind"],obj["color"],tuple(tuple(p) for p in obj["points"]),obj["label"])

def validate_marks(marks):
    marks=tuple(marks)
    if len(marks)>MAX_ITEMS or any(not isinstance(m,Mark) for m in marks) or sum(len(m.points) for m in marks)>MAX_POINTS:raise ValueError("Annotation budget exceeded.")
    return marks

def erase_marks(marks,x,y,rx,ry):
    """Remove a whole stroke or marker on proximity in screen-scaled coordinates."""
    if not all(math.isfinite(v) for v in (x,y,rx,ry)) or rx<=0 or ry<=0:raise ValueError("Invalid eraser radius.")
    def hit(m):
        a=[((px-x)/rx,(py-y)/ry) for px,py in m.points]
        if any(u*u+v*v<=1 for u,v in a):return True
        for (u,v),(w,z) in zip(a,a[1:]):
            dx,dy=w-u,z-v; d=dx*dx+dy*dy
            if d:
                t=max(0,min(1,-(u*dx+v*dy)/d))
                if (u+t*dx)**2+(v+t*dy)**2<=1:return True
        return False
    return tuple(m for m in marks if not hit(m))
