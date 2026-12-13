"""Display-only colour lookup tables and level adjustment."""
import numpy as np
_COLORS={
 "Grayscale":((0,0,0),(255,255,255)),
 "Inverse grayscale":((255,255,255),(0,0,0)),
 "Amber":((0,0,0),(85,34,9),(200,111,22),(255,242,180)),
 "Blue":((0,0,0),(8,37,90),(39,141,208),(230,250,255)),
 "Copper":((0,0,0),(83,41,22),(181,102,54),(255,205,150)),
 "Sepia":((0,0,0),(75,59,40),(163,137,95),(255,244,211)),
 "Green":((0,0,0),(6,64,32),(43,159,82),(225,255,207)),
 "Ocean":((0,0,18),(8,45,108),(0,138,168),(209,255,238)),
 "Violet":((0,0,0),(55,17,91),(161,79,184),(255,226,248)),
 "Fire":((0,0,0),(107,6,35),(220,66,10),(255,234,112),(255,255,238)),
 "Teal–Gold":((12,17,55),(38,68,121),(30,133,139),(100,190,102),(250,230,60)),
 "Spectrum":((26,9,78),(32,76,193),(15,175,210),(88,222,77),(255,199,23),(212,29,20)),
 "Black–White–Red":((0,0,0),(255,255,255),(180,0,0)),
 "Blue–White–Black":((15,65,165),(255,255,255),(0,0,0)),
 "Red–White–Blue":((112,13,26),(218,99,72),(245,245,245),(76,142,217),(18,42,117)),
 "Seismic":((18,42,117),(76,142,217),(245,245,245),(218,99,72),(112,13,26)),
}
RSD_DEFAULT = "Thermal"
RADAR_DEFAULT = "Grayscale"
SEISMIC_DEFAULT = "SonarDZPRO Seismic"


def _sonar_lut(name):
    # sonarMain3122.m, paletteList entries 1 (hot) and 7 (colorRamp).
    if name == RSD_DEFAULT:
        i = np.arange(1,257,dtype=float)
        rgb = np.clip(np.column_stack((i/96,(i-96)/96,(i-192)/64)),0.,1.)
    else:
        anchors = np.array([[.05,.12,.48],[.16,.54,.85],[1.,1.,1.],
                            [.89,.36,.21],[.44,.03,.09]])
        rgb = np.column_stack([np.interp(np.linspace(0,1,256),np.linspace(0,1,5),c)
                               for c in anchors.T])
    return np.floor(255*rgb+.5).astype(np.uint8)


PALETTE_NAMES=(RSD_DEFAULT,SEISMIC_DEFAULT)+tuple(n for n in _COLORS if n!="Inverse grayscale")
def palette(name,inverse=False):
    if name in (RSD_DEFAULT,SEISMIC_DEFAULT):
        lut=_sonar_lut(name)
        return lut[::-1].copy() if inverse else lut
    anchors=np.asarray(_COLORS[name],dtype=float)
    x=np.linspace(0,1,len(anchors)); q=np.linspace(0,1,256)
    lut=np.rint(np.column_stack([np.interp(q,x,anchors[:,i]) for i in range(3)])).astype(np.uint8)
    return lut[::-1].copy() if inverse else lut
def adjusted_levels(base,brightness,contrast):
    lo,hi=map(float,base)
    if not np.isfinite([lo,hi,brightness,contrast]).all() or not lo<hi or not -1<=brightness<=1 or not .1<=contrast<=10:
        raise ValueError("Invalid display levels.")
    width=hi-lo
    mid=lo+width/2-brightness*width
    half=width/(2*contrast)
    return mid-half,mid+half
