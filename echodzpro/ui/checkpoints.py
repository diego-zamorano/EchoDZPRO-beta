"""Session-only project snapshots; acquisition amplitudes are never copied."""
from dataclasses import dataclass
from copy import deepcopy
from echodzpro.projects import Project


@dataclass(frozen=True)
class Checkpoint:
    entries: tuple
    active_id: str
    metadata: tuple
    selected: dict
    active_by_file: dict
    demo: bool
    annotations: dict
    cuts: dict
    cut_metadata: dict
    air_references: dict
    cut_reserved_bytes: int
    rsd_crs: str
    rsd_crs_origin: str
    max_commands: int
    max_bytes: int

    @classmethod
    def capture(cls, session):
        project = session.project
        if project is None:
            raise ValueError("No project is open.")
        return cls(project.entries, project.active_id, tuple(session._metadata.values()),
                   dict(session._selected), dict(session._active_by_file), session.demo,
                   dict(project._annotations), deepcopy(project._cuts),
                   deepcopy(project._cut_metadata), dict(project._air_references),
                   project._cut_reserved_bytes, project.rsd_crs, project.rsd_crs_origin,
                   project._max_commands, project._max_bytes)

    def materialize(self):
        project = Project(self.entries, self.active_id, max_commands=self.max_commands,
                          max_bytes=self.max_bytes, rsd_crs=self.rsd_crs,
                          rsd_crs_origin=self.rsd_crs_origin)
        project._annotations = dict(self.annotations)
        project._cuts = deepcopy(self.cuts)
        project._cut_metadata = deepcopy(self.cut_metadata)
        project._air_references = dict(self.air_references)
        project._cut_reserved_bytes = self.cut_reserved_bytes
        return project
