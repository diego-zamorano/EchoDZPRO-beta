"""Project state: independent original streams and their picking histories."""
from dataclasses import dataclass, replace
from pathlib import Path
import re
from echodzpro.airborne_surface import SurfaceReference
from echodzpro.domain import AxisKind, Profile, Modality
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
    surface_reference: SurfaceReference | None = None
    surface_csv_sha256: str | None = None

    def __post_init__(self):
        text(self.id, "Profile ID")
        if not isinstance(self.processing, Stack):
            raise TypeError("Expected processing Stack.")
        object.__setattr__(self, "path", Path(self.path).resolve())
        if not isinstance(self.profile, Profile):
            raise TypeError("Expected Profile.")
        self.processing.validate_profile(self.profile)
        if self.profile.modality is Modality.SIDEVU:
            if self.catalog is not None:
                raise ValueError(f"{self.profile.modality} cannot contain picking.")
        elif not isinstance(self.catalog, PickingCatalog) or self.catalog.profile is not self.profile:
            raise ValueError("Picking catalog must belong to original profile.")
        reference = self.surface_reference
        digest = self.surface_csv_sha256
        if reference is None:
            if digest is not None:
                raise ValueError("Surface CSV identity requires a surface reference.")
            return
        if not isinstance(reference, SurfaceReference):
            raise TypeError("Expected SurfaceReference.")
        if self.profile.modality is not Modality.AIRBORNE or not any(
            axis.kind == AxisKind.TWO_WAY_TIME and axis.unit == "ns" for axis in self.profile.sample_axes
        ):
            raise ValueError("Surface reference requires an airborne profile with two-way time in nanoseconds.")
        keys = reference.trace_keys
        if len(keys) != self.profile.shape[1] or any(self.profile.position_of(key) is None for key in keys):
            raise ValueError("Surface reference must identify every original trace of the airborne profile.")
        if digest is not None and (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("Invalid surface CSV SHA-256.")

    @classmethod
    def create(cls, id, path, profile):
        return cls(id, path, profile, None if profile.modality is Modality.SIDEVU else PickingCatalog(profile))


class Project:
    """In-memory project session, single-threaded; history is per profile."""
    def __init__(self, entries, active_id=None, *, max_commands=100, max_bytes=None, rsd_crs=DEFAULT_RSD_CRS, rsd_crs_origin="default interpretation"):
        entries = tuple(entries)
        if not entries or any(not isinstance(e, Entry) for e in entries):
            raise ValueError("At least one valid profile is required.")
        self._max_commands, self._max_bytes = max_commands, max_bytes
        from .history import HistoryPool
        self._history_pool=HistoryPool(max(256*1024**2,max_bytes or 0))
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
        self._histories = {e.id: History(e.catalog, max_commands=max_commands, max_bytes=self._history_budget(e),pool=self._history_pool)
                           for e in entries if e.catalog is not None}
        self._processing = {e.id: LayerHistory(e.processing) for e in entries}
        self._annotations={}
        # Validated visual preferences for the optional 3D project scene.
        self._scene3d_state=None
        self._scene3d_base=None
        self._scene3d_staging_root=None
        self._air_references={}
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
                                     max_bytes=self._history_budget(e),pool=self._history_pool) for e in entries if e.catalog is not None}
        new_processing = {e.id: LayerHistory(e.processing) for e in entries}
        self._entries.update((e.id,e) for e in entries)
        self._histories.update(new_histories)
        self._processing.update(new_processing)

    def _history_budget(self,entry):
        """Bound default undo storage for large profiles; explicit limits win.

        This is a conservative logical history estimate, not a reservation or
        a guarantee on process RSS. Old commands are still evicted at the cap.
        """
        if self._max_bytes is not None:return self._max_bytes
        return min(256*1024**2,max(64*1024**2,entry.profile.shape[1]*3072))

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
            self._air_references.pop(id,None)
            for k in tuple(self._annotations):
                if k[0]==id:self._annotations.pop(k)
            history=self._histories.pop(id,None)
            if history is not None:self._history_pool.unregister(history)
            self._processing.pop(id)
        if self._active_id in ids:
            self._active_id = next(iter(self._entries))

    def marks(self,id,paired=False):
        return self._annotations.get((id,paired),())

    def air_reference(self,id):
        if id not in self._entries:
            raise ValueError("Unknown profile.")
        return self._air_references.get(id)

    def surface_reference(self, id):
        if id not in self._entries:
            raise ValueError("Unknown profile.")
        return self._entries[id].surface_reference

    def set_surface_reference(self, id, reference, *, csv_sha256=None):
        entry = self._entries.get(id)
        if entry is None or entry.profile.modality is not Modality.AIRBORNE:
            raise ValueError("Surface reference requires an airborne profile.")
        self._entries[id] = replace(entry, surface_reference=reference, surface_csv_sha256=csv_sha256)

    def attach_airborne_navigation(self, id, path, *, token=None):
        """Attach an operator-confirmed trace-matched CSV to an open BIN profile."""
        from echodzpro.readers.airborne_navigation import prepare_airborne_navigation

        entry = self._entries.get(id)
        if entry is None:
            raise ValueError("Navigation attachment requires an airborne BIN profile.")
        pending = prepare_airborne_navigation(entry.profile, path, token=token)
        return self.commit_airborne_navigation(id, pending, token=token)

    def commit_airborne_navigation(self, id, pending, *, token=None):
        """Publish navigation prepared for the original profile on the project thread."""
        from echodzpro.readers.airborne_navigation import PendingAirborneNavigation

        if type(pending) is not PendingAirborneNavigation:
            raise TypeError("Expected prepared airborne navigation.")
        entry = self._entries.get(id)
        if entry is None or entry.profile is not pending.original:
            raise ValueError("Airborne profile changed during navigation attachment.")
        history = self.history(id)
        catalog = history.current._with_navigation(pending.updated)
        updated = replace(entry, profile=pending.updated, catalog=catalog)

        def check():
            pending.token.check()
            if token is not None and token is not pending.token:
                token.check()

        history._rebind_navigation(catalog, check=check)
        self._entries[id] = updated
        return updated.profile

    def set_air_reference(self,id,reference):
        from echodzpro.airborne_geometry import AirReference
        if id not in self._entries or self._entries[id].profile.modality is not Modality.AIRBORNE:
            raise ValueError("Air reference requires an airborne profile.")
        if reference is None:
            self._air_references.pop(id,None)
        elif isinstance(reference,AirReference):
            self._air_references[id]=reference
        else:
            raise TypeError("Expected AirReference.")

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
        entries = []
        for e in self._entries.values():
            catalog = self._histories[e.id].current if e.id in self._histories else None
            processing = self._processing[e.id].current
            if catalog is not e.catalog or processing is not e.processing:
                e = replace(e, catalog=catalog, processing=processing)
            entries.append(e)
        return tuple(entries)
