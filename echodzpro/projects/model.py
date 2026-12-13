"""Project state: independent original streams and their picking histories."""
from dataclasses import dataclass
from pathlib import Path
from echodzpro.domain import Profile, Modality
from echodzpro.domain.identity import text
from echodzpro.picking import PickingCatalog
from .history import History
from echodzpro.processing import Stack, LayerHistory
from echodzpro.rsd_crs import DEFAULT_RSD_CRS, validate_rsd_crs, is_rsd


@dataclass(frozen=True, slots=True)
class Entry:
    id: str
    path: Path
    profile: Profile
    catalog: PickingCatalog | None
    processing: Stack = Stack()

    def __post_init__(self):
        text(self.id, "Profile ID")
        if not isinstance(self.processing, Stack):
            raise TypeError("Expected processing Stack.")
        object.__setattr__(self, "path", Path(self.path).resolve())
        if not isinstance(self.profile, Profile):
            raise TypeError("Expected Profile.")
        self.processing.validate_profile(self.profile)
        if self.profile.modality in (Modality.SIDEVU,Modality.AIRBORNE):
            if self.catalog is not None:
                raise ValueError(f"{self.profile.modality} cannot contain picking.")
        elif not isinstance(self.catalog, PickingCatalog) or self.catalog.profile is not self.profile:
            raise ValueError("Picking catalog must belong to original profile.")

    @classmethod
    def create(cls, id, path, profile):
        return cls(id, path, profile, None if profile.modality in (Modality.SIDEVU,Modality.AIRBORNE) else PickingCatalog(profile))


class Project:
    """In-memory project session, single-threaded; history is per profile."""
    def __init__(self, entries, active_id=None, *, max_commands=100, max_bytes=64*1024**2, rsd_crs=DEFAULT_RSD_CRS, rsd_crs_origin="default interpretation"):
        entries = tuple(entries)
        if not entries or any(not isinstance(e, Entry) for e in entries):
            raise ValueError("At least one valid profile is required.")
        self._max_commands, self._max_bytes = max_commands, max_bytes
        self._entries = {e.id: e for e in entries}
        self._rsd_crs = validate_rsd_crs(rsd_crs)
        if rsd_crs_origin not in ("default interpretation", "user selected"):
            raise ValueError("Invalid RSD CRS provenance.")
        if rsd_crs_origin=="default interpretation" and self._rsd_crs!=DEFAULT_RSD_CRS:
            raise ValueError("Default RSD CRS must be WGS84.")
        self._rsd_crs_origin=rsd_crs_origin
        if len(self._entries) != len(entries):
            raise ValueError("Duplicate profile IDs.")
        if len({e.profile.source for e in entries}) != len(entries):
            raise ValueError("Duplicate source streams.")
        self._histories = {e.id: History(e.catalog, max_commands=max_commands, max_bytes=max_bytes)
                           for e in entries if e.catalog is not None}
        self._processing = {e.id: LayerHistory(e.processing) for e in entries}
        self._annotations={}
        self._cuts={}
        self._cut_metadata={}
        self._cut_reserved_bytes=0
        self._active_id = entries[0].id if active_id is None else active_id
        if self._active_id not in self._entries:
            raise ValueError("Unknown active profile.")

    def append_entries(self, entries):
        """Validate the whole batch before publishing; keep existing histories."""
        entries = tuple(entries)
        if not entries or any(not isinstance(e, Entry) for e in entries):
            raise ValueError("At least one valid new profile is required.")
        ids = [e.id for e in entries]
        sources = [e.profile.source for e in entries]
        if len(set(ids)) != len(ids) or set(ids) & self._entries.keys():
            raise ValueError("Duplicate profile IDs.")
        if len(set(sources)) != len(sources) or set(sources) & {e.profile.source for e in self._entries.values()}:
            raise ValueError("Duplicate source streams.")
        new_histories = {e.id: History(e.catalog, max_commands=self._max_commands,
                                     max_bytes=self._max_bytes) for e in entries if e.catalog is not None}
        new_processing = {e.id: LayerHistory(e.processing) for e in entries}
        self._entries.update((e.id,e) for e in entries)
        self._histories.update(new_histories)
        self._processing.update(new_processing)

    def reorder_recordings(self, digests):
        """Move complete acquisitions, retaining channel order and per-ID histories."""
        groups = {}
        for key, entry in self._entries.items():
            groups.setdefault(entry.profile.source.sha256, []).append(key)
        order = tuple(digests)
        if len(order) != len(groups) or set(order) != groups.keys():
            raise ValueError("Expected every recording exactly once.")
        if order == tuple(groups):
            return False
        self._entries = {key: self._entries[key] for digest in order for key in groups[digest]}
        return True

    def remove_entries(self, ids):
        """Remove only from this project; never delete source files."""
        ids = set(ids)
        if not ids or not ids <= self._entries.keys():
            raise ValueError("Unknown profile selection.")
        if ids == self._entries.keys():
            raise ValueError("Use session clear to remove all recordings.")
        for id in ids:
            self._entries.pop(id)
            self._cuts.pop(id,None)
            self._cut_metadata.pop(id,None)
            for k in tuple(self._annotations):
                if k[0]==id:self._annotations.pop(k)
            self._histories.pop(id,None)
            self._processing.pop(id)
        if self._active_id in ids:
            self._active_id = next(iter(self._entries))

    def marks(self,id,paired=False):
        return self._annotations.get((id,paired),())

    def set_marks(self,id,paired,marks):
        from echodzpro.annotations import validate_marks
        if id not in self._entries or type(paired) is not bool:raise ValueError("Unknown annotation view.")
        if paired and self._entries[id].profile.modality is not Modality.SIDEVU:raise ValueError("Paired view requires SideVu.")
        marks=validate_marks(marks)
        if marks:self._annotations[(id,paired)]=marks
        else:self._annotations.pop((id,paired),None)

    @property
    def has_rsd(self): return any(is_rsd(e.profile) for e in self._entries.values())

    @property
    def rsd_crs(self): return self._rsd_crs

    @property
    def rsd_crs_origin(self): return self._rsd_crs_origin

    def set_rsd_crs(self, value):
        if not self.has_rsd:
            raise ValueError("No RSD recording in project.")
        value=validate_rsd_crs(value)
        changed=(value,self._rsd_crs_origin)!=(self._rsd_crs,"user selected")
        self._rsd_crs=value
        self._rsd_crs_origin="user selected"
        return changed

    def restore_rsd_crs(self,value,origin):
        if not self.has_rsd: raise ValueError("No RSD recording in project.")
        value=validate_rsd_crs(value)
        if origin not in ("default interpretation","user selected") or (origin=="default interpretation" and value!=DEFAULT_RSD_CRS):
            raise ValueError("Invalid RSD CRS provenance.")
        self._rsd_crs,self._rsd_crs_origin=value,origin

    @property
    def active_id(self): return self._active_id

    def select(self, id):
        if id not in self._entries:
            raise KeyError(id)
        self._active_id = id

    def history(self, id=None):
        id = self._active_id if id is None else id
        if id not in self._entries:
            raise KeyError(id)
        if id not in self._histories:
            raise ValueError("Picking is disabled in SideVu.")
        return self._histories[id]

    def processing_history(self, id=None):
        return self._processing[self._active_id if id is None else id]

    @property
    def entries(self):
        return tuple(Entry(e.id, e.path, e.profile, self._histories[e.id].current if e.id in self._histories else None, self._processing[e.id].current)
                     for e in self._entries.values())
