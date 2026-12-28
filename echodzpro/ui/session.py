"""UI-facing session and capabilities; no Qt dependency.

A channel is a decoded profile, not a modality slot. The reader supplies
frequency metadata when known; absence is explicit, not inferred.
"""
from dataclasses import dataclass
from numbers import Real
import math
from .sidevu import side_of
from echodzpro.domain import Modality, SourceIdentity
from echodzpro.projects import Project
from echodzpro.readers import preflight_many

def recording_family(entry):
    """Group RSD channels together; keep seismic and radar types separate."""
    p = entry.profile
    if p.modality in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU):
        return "RSD"
    return str(p.modality)

def modality_label(modality):
    """Presentation name; keep the underlying modality and project keys stable."""
    return 'Acoustic Seismics' if modality is Modality.SEISMICS else str(modality)

@dataclass(frozen=True, slots=True)
class ChannelInfo:
    source: SourceIdentity
    frequency_khz: float | None = None
    side: str | None = None
    frequency_band_khz: tuple[float,float] | None = None

    def __post_init__(self):
        if not isinstance(self.source, SourceIdentity):
            raise TypeError("Expected source identity.")
        f = self.frequency_khz
        if f is not None:
            if isinstance(f, bool) or not isinstance(f, Real) or not math.isfinite(f) or f <= 0:
                raise ValueError("Frequency must be finite and positive in kHz.")
        band=self.frequency_band_khz
        if band is not None and (f is not None or not isinstance(band,tuple) or len(band)!=2 or any(isinstance(v,bool) or not isinstance(v,Real) or not math.isfinite(v) or v<=0 for v in band) or band[0]>=band[1]):
            raise ValueError("Invalid frequency band.")
        if self.side not in (None, "Port", "Starboard", "Combined"):
            raise ValueError("Unknown SideVu side.")

def channel_label(entry, info=None):
    p = entry.profile
    parts = [modality_label(p.modality), p.source.stream]
    if side_of(p) and (info is None or info.side is None): parts.append(side_of(p))
    if info is not None:
        if info.source != p.source:
            raise ValueError("Channel metadata belongs to another stream.")
        if p.modality is not Modality.SIDEVU and info.side is not None:
            raise ValueError("Side metadata is only supported for SideVu.")
        if info.side:
            parts.append(info.side)
        if info.frequency_khz is not None:
            parts.append(f"{info.frequency_khz:g} kHz")
        if info.frequency_band_khz is not None:
            a,b=info.frequency_band_khz
            parts.append(f"{a:g}–{b:g} kHz")
    return " | ".join(parts)

@dataclass(frozen=True, slots=True)
class Capabilities:
    add: bool = False
    delete: bool = False
    properties: bool = False
    undo: bool = False
    redo: bool = False
    picking: bool = False
    reset_view: bool = False

class Session:
    def __init__(self):
        self.project = None
        self._metadata = {}
        self._selected = {}
        self._active_by_file = {}
        self.candidates = ()
        self.demo = False

    def attach(self, project, *, metadata=(), demo=False):
        if not isinstance(project, Project):
            raise TypeError("Expected Project.")
        entries = project.entries
        ids = [e.profile.source for e in entries]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate source streams; use one entry per decoded stream.")
        mapping = {}
        for info in metadata:
            if not isinstance(info, ChannelInfo) or info.source not in ids or info.source in mapping:
                raise ValueError("Unknown or duplicate channel metadata.")
            mapping[info.source] = info
        for e in entries:
            channel_label(e, mapping.get(e.profile.source))
        self.project, self._metadata, self._selected = project, mapping, {}
        self._active_by_file = {}
        self.demo = bool(demo)
        self.candidates = ()

    def append(self, project, *, metadata=()):
        """Keep the original Project object and histories alive."""
        if self.project is None or self.demo:
            raise ValueError("No real acquisition session to append to.")
        # Reuse attach's metadata validation without mutating this session.
        check = Session()
        check.attach(project, metadata=metadata)
        old_digests={e.profile.source.sha256 for e in self.entries}
        if old_digests & {e.profile.source.sha256 for e in check.entries}:
            raise ValueError("Duplicate recording content.")
        self.project.append_entries(check.entries)
        for e in check.entries:
            reference=project.air_reference(e.id)
            if reference is not None:
                self.project.set_air_reference(e.id,reference)
            for paired in (False,True):
                marks=project.marks(e.id,paired)
                if marks:self.project.set_marks(e.id,paired,marks)
        self._metadata.update(check._metadata)

    @property
    def recordings(self):
        """Content identities and paths in the current project order."""
        recordings={}
        for e in self.entries:recordings.setdefault(e.profile.source.sha256,e.path)
        return tuple(recordings.items())

    def select_recording(self, digest):
        candidates=[e for e in self.entries if e.profile.source.sha256==digest]
        if not candidates:
            raise ValueError("Unknown recording.")
        preferred=self._active_by_file.get(digest)
        order = {"Traditional": 0, "ClearVu": 1, "SideVu": 2}
        first = min(candidates, key=lambda e: order.get(str(e.profile.modality), 3))
        self.select(next((e.id for e in candidates if e.id==preferred), first.id))

    def remove_recordings(self, digests):
        digests=set(digests)
        entries=self.entries
        known={e.profile.source.sha256 for e in entries}
        if not digests or not digests <= known:
            raise ValueError("Unknown recording selection.")
        removed=[e for e in entries if e.profile.source.sha256 in digests]
        if digests==known:
            self.clear()
            return
        self.project.remove_entries(e.id for e in removed)
        for e in removed:
            self._metadata.pop(e.profile.source,None)
            self._selected.pop(e.id,None)
        for digest in digests:
            self._active_by_file.pop(digest,None)
        if self.active:
            self.select_recording(self.active.profile.source.sha256)

    def clear(self):
        self.project = None
        self._metadata = {}
        self._selected = {}
        self._active_by_file = {}
        self.candidates = ()
        self.demo = False

    def inspect(self, paths):
        # Candidates are NOT decoded channels; keep any loaded project intact.
        result = preflight_many(paths)
        self.candidates = result
        return result

    @property
    def entries(self):
        return () if self.project is None else self.project.entries

    @property
    def active(self):
        if self.project is None:
            return None
        return next(e for e in self.entries if e.id == self.project.active_id)

    def label(self, entry):
        return channel_label(entry, self._metadata.get(entry.profile.source))

    def frequency_label(self,entry):
        """Return only the documented channel frequency, never a sampling-rate guess."""
        info=self._metadata.get(entry.profile.source)
        if info is None:return ''
        if info.frequency_khz is not None:return f'{info.frequency_khz:g} kHz'
        if info.frequency_band_khz is not None:
            a,b=info.frequency_band_khz
            return f'{a:g}–{b:g} kHz'
        return ''

    def compact_label(self, entry, *, within_recording=False, include_frequency=True):
        """Readable selector label; disambiguate duplicate names without dropping IDs."""
        def base(e):
            p=e.profile
            info=self._metadata.get(p.source)
            parts=[modality_label(p.modality)]
            if p.modality is Modality.AIRBORNE:
                parts.append(("ReflexW "+p.source.stream.split(":")[-1]) if p.source.stream.startswith("air:reflex:") else p.source.stream.split(":")[-1].upper())
            if side_of(p) and (info is None or info.side is None): parts.append(side_of(p))
            if info:
                if info.side: parts.append(info.side)
                if include_frequency and info.frequency_khz is not None: parts.append(f"{info.frequency_khz:g} kHz")
                if include_frequency and info.frequency_band_khz is not None:
                    a,b=info.frequency_band_khz
                    parts.append(f"{a:g}–{b:g} kHz")
            return " — ".join(parts)
        label=base(entry)
        candidates=tuple(e for e in self.entries if not within_recording or e.profile.source.sha256==entry.profile.source.sha256)
        matches=[e for e in candidates if base(e)==label]
        if len(matches)>1 and not include_frequency:
            label+=f" — Ch. {next(i for i,e in enumerate(matches,1) if e.id==entry.id)}"
        elif len(matches)>1:
            label+=f" [{entry.profile.source.stream}]"
            if sum(base(e)==base(entry) and e.profile.source.stream==entry.profile.source.stream for e in candidates)>1:
                label+=f" ({entry.path.name}; {entry.id})"
        return label

    def select(self, id):
        if self.project is None:
            raise ValueError("No loaded project.")
        previous=self.active
        self.project.select(id)
        if previous is not None:
            self._active_by_file[previous.profile.source.sha256]=previous.id
        self._active_by_file[self.active.profile.source.sha256]=id

    @property
    def selected_horizon(self):
        e = self.active
        if e is None or e.catalog is None:
            return None
        id = self._selected.get(e.id, e.catalog.active_id)
        if id not in {h.id for h in e.catalog.horizons}:
            id = e.catalog.active_id
        return e.catalog.get(id)

    def select_horizon(self, id):
        e = self.active
        if e is None or e.catalog is None:
            raise ValueError("Picking unavailable.")
        e.catalog.get(id)
        # UI selection is navigation, not a history command.
        self._selected[e.id] = id

    @property
    def capabilities(self):
        e = self.active
        if e is None:
            return Capabilities()
        if e.catalog is None:
            return Capabilities(reset_view=True)
        h = self.selected_horizon
        history = self.project.history()
        return Capabilities(add=True, delete=not h.protected and not h.locked and len(e.catalog.horizons)>1,
                            properties=True, undo=history.can_undo, redo=history.can_redo,
                            picking=True, reset_view=True)

    def execute(self, action, **changes):
        cap = self.capabilities
        if action not in ("add","delete","properties","undo","redo") or not getattr(cap, action):
            raise ValueError("Action unavailable for current profile.")
        history = self.project.history()
        h = self.selected_horizon
        if action == "add":
            result = history.apply("Add horizon", lambda c: c.add(color=changes.get("color")))
            self.select_horizon(result.active_id)
        elif action == "delete":
            result = history.apply("Delete horizon", lambda c: c.delete(h.id))
        elif action == "properties":
            result = history.apply("Horizon properties", lambda c: c.properties(h.id, **changes))
        else:
            result = getattr(history, action)()
        # Do not retain a stale selected ID after deletion or undo.
        if self._selected.get(self.active.id) not in {h.id for h in result.horizons}:
            self._selected[self.active.id] = result.active_id
        return result

    def apply_picks(self, updates, *, label="Edit picks", expected=None):
        from echodzpro.picking.unified import apply_updates
        e=self.active
        h=self.selected_horizon
        if e is None or h is None or h.locked or not h.visible:
            raise ValueError("No unlocked visible active horizon.")
        if expected is not None and (e.profile.source,h.id,e.catalog) != expected:
            raise ValueError("Picking context changed; discard the preview.")
        return self.project.history().apply(label,lambda c:apply_updates(c,h.id,updates))

    def apply_rsd_picks(self, updates, *, label="Edit sonar picks", expected=None):
        """Compatibility alias for earlier callers."""
        return self.apply_picks(updates,label=label,expected=expected)
