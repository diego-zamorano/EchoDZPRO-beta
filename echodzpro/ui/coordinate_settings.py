"""Per-recording interpretations for missing horizontal reference metadata."""
from echodzpro.rsd_crs import crs_options, effective_rsd_crs, is_rsd


def key(p):
    suffix = f"/navigation/{p.navigation_sha256}" if p.navigation_sha256 is not None else ""
    return f"reference/{p.source.sha256}/{p.source.stream}{suffix}"


def reference(p,project,settings):
    native = effective_rsd_crs(p,project)
    c = p.coordinates
    if native or is_rsd(p) or c is None:
        return native
    if settings.contains(key(p)):
        return settings.value(key(p),type=str) or None
    # The Dickson UTM geometry was independently confirmed for this acquisition.
    if (p.source.stream=="bubbles:bin" and c.x_unit==c.y_unit=="m" and
            p.source.sha256=="d9f9b2d7dae6d62236102d255c14b005f61452de5ac55e5d978869567e51938f"):
        return "EPSG:32718"
    if c.x_unit == c.y_unit == "deg":
        if p.source.stream=="bubbles:txt" and not settings.value("txt/"+p.source.sha256,True,type=bool):
            return None
        return "EPSG:4326"
    return None


def resolve_import(window, project, operation):
    from .utm_compare import candidates, choose
    settings = window.track_plot.map_settings
    known = {key(e.profile) for e in window.session.project.entries} if operation=="append" and window.session.project else set()
    pending = {}
    for entry in project.entries:
        p = entry.profile
        if key(p) in known or settings.contains(key(p)) or is_rsd(p) or reference(p,project,settings):
            continue
        if candidates(p) is not None:
            pending[key(p)] = entry
    shared = None
    for i, entry in enumerate(pending.values()):
        p = entry.profile
        code = shared
        if code is None:
            code, batch = choose(window,entry.path.name,candidates(p),remaining=len(pending)-i-1)
            if batch and code != "custom":
                shared = code
        if code == "custom":
            select_reference(window,entry,project,False)
        elif code is not None:
            settings.setValue(key(p),code)
    if pending:
        settings.sync()


def configure(window):
    active = window.session.active
    if not active:
        return
    p = active.profile
    if is_rsd(p):
        return window.rsd_datum_settings()
    if select_reference(window,active,window.session.project,True):
        window.plot.measurement.clear()
        window.refresh()


def select_reference(window,active,project,compare):
    from .utm_compare import candidates, choose
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from echodzpro.exports import _source
    from .basemap import projected_track
    from echodzpro.georeference import native_track
    p = active.profile
    c = p.coordinates
    if c is None or c.crs:
        return
    settings = window.track_plot.map_settings
    current = reference(p,project,settings)
    tracks = candidates(p) if compare else None
    if tracks is not None:
        choice,_ = choose(window,active.path.name,tracks,current)
        if choice is None:
            return
        if choice != "custom":
            settings.setValue(key(p),choice)
            settings.sync()
            return True
    if c.x_unit == c.y_unit == "deg":
        options = list(crs_options(current))
    else:
        options = [("Local XY / unassigned",None)]
        if c.x_unit == c.y_unit == "m":
            options += [(f"WGS 84 / UTM zone {zone}{side} (EPSG:{base+zone})", f"EPSG:{base+zone}")
                        for side,base in (("S",32700),("N",32600)) for zone in range(1,61)]
        if current and current not in dict(options).values():
            options.append((current,current))
    options.append(("Other horizontal CRS...","custom"))
    selected = next(i for i,(_,code) in enumerate(options) if code==current)
    label,ok = QInputDialog.getItem(window,"Coordinate reference system",
        f"{active.path.name}\nSource coordinates ({c.x_unit}, {c.y_unit}). Remembered on this PC.",
        [name for name,_ in options],selected,False)
    if not ok:
        return
    code = dict(options)[label]
    if code == "custom":
        code,ok = QInputDialog.getText(window,"Horizontal CRS","EPSG code or CRS name:")
        if not ok or not code.strip():
            return
    try:
        if code:
            code = _source(p,code)[0].to_string()
            track = native_track(p)
            if track is not None:
                projected_track(track,p,project,crs=code)
    except (ValueError,RuntimeError) as exc:
        QMessageBox.warning(window,"Invalid coordinate reference",str(exc))
        return
    settings.setValue(key(p),code or "")
    settings.sync()
    return True


def raw_settings(window,path,companion):
    """One prompt for raw sampling. Do not attach ambiguous or reversed GPS."""
    from .qt_filter_form import parameters
    binary = path.suffix.lower()==".bin"
    fields = [("Sampling frequency (Hz)",8000.,.001,1e9)]
    if binary:
        if not companion:
            candidates = [path.with_name(path.stem+suffix) for suffix in ("_LatLon.csv","_UTM.csv")]
            companion = next((f for f in candidates if f.is_file()),None)
        samples = 7920
        if companion and companion.name.lower().endswith(("_latlon.csv","_utm.csv")):
            # A tentative default only. The decoder validates every row and ID.
            with companion.open("rb") as f:
                f.seek(max(0,companion.stat().st_size-2048))
                lines = f.read().strip().splitlines()
            if lines:
                last = lines[-1].rsplit(b",",1)[-1].strip()
                if last.isdigit() and 0 < int(last) and path.stat().st_size % (4*int(last)) == 0:
                    inferred = path.stat().st_size//(4*int(last))
                    if 2 <= inferred <= 10000000:
                        samples = inferred
        fields.append(("Samples per trace",samples,2,10000000,int))
    note = "Confirm sampling for this headerless recording."
    if companion:
        note += f" GPS file: {companion.name}."
    if companion and companion.name.lower().endswith("_utm.csv"):
        note += " The zone can be changed in Settings."
    values = parameters(window,path.name,fields,note)
    if values is None:
        return None
    result = dict(sample_rate_hz=values[0],csv_path=str(companion) if companion else None)
    if binary:
        result["samples_per_trace"]=values[1]
    return result
