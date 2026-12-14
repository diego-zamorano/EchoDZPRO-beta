import json

import numpy as np
import pytest

from echodzpro.airborne_geometry import AirReference
from echodzpro.airborne_surface import SurfaceReference
from echodzpro.domain import Axis, Modality, Profile, SourceIdentity, TraceKey
from echodzpro.picking.catalog import Pick, PickingCatalog, Provenance
from echodzpro.picking.files import load_picking, save_picking
from echodzpro.picking.unified import apply_updates, manual_segment, native_pick, smart_anchors
from echodzpro.projects import Entry, Project, ProjectError, load_project, save_project


def _profile(path, modality, stream):
    time = [-75., 0., 75.] if stream.startswith("air:reflex:") else [0., 75., 150.]
    return Profile(
        source=SourceIdentity.from_file(path, stream=stream), modality=modality,
        amplitudes=np.arange(9, dtype=np.int16).reshape(3, 3), amplitude_unit="counts",
        record_ids=[20, 3, 15], sample_axes=[Axis("two_way_time", time, "ns")],
    )


def _load(path, source, modality, metadata=None):
    if source.stream in ("air:ad1", "air:ad2"):
        assert metadata == {"samples": 3, "dt_ns": 75.}
    return _profile(path, modality, source.stream)


@pytest.fixture
def entries(tmp_path):
    air_path = tmp_path / "sample.bin"
    air_path.write_bytes(b"airborne source")
    other_path = tmp_path / "other.dat"
    other_path.write_bytes(b"independent recording")
    return (
        Entry.create("air", air_path, _profile(air_path, Modality.AIRBORNE, "air:ad1")),
        Entry.create("other", other_path, _profile(other_path, Modality.SEISMICS, "test")),
    )


def _reference(profile):
    return SurfaceReference([profile.key_at(i) for i in (2, 0, 1)], [132.5, np.nan, 110.25])


def test_airborne_picking_preserves_signed_instrument_time(tmp_path, entries):
    source = entries[0].path
    profile = _profile(source, Modality.AIRBORNE, "air:reflex:00r")
    project = Project([Entry.create("reflex", source, profile)])
    project.set_air_reference("reflex", AirReference(0., .3, "User declared datum"))
    path = tmp_path / "flight.echo"
    save_project(project, path)
    manifest = json.loads(path.read_bytes())
    manifest["profiles"][0]["catalog"] = None
    path.write_text(json.dumps(manifest))
    project = load_project(path, _load)
    entry = project.entries[0]
    profile = entry.profile
    assert entry.catalog.unit == "ns" and not entry.catalog.horizons[0].protected
    history = project.history()
    assert native_pick(profile, 0, 0) == (profile.key_at(0), Pick.for_profile(profile, -75.))
    edits = manual_segment(profile, [(0, 0), (2, 1)])
    assert edits[1] == (profile.key_at(1), Pick.for_profile(profile, -37.5, Provenance.INTERPOLATED))
    with pytest.raises(ValueError, match="sampled support"):
        history.apply("Invalid pick", lambda c: c.edit(1, [(profile.key_at(0), Pick.for_profile(profile, -76.))]))
    seismic = entries[1]
    signed_pick = Pick.for_profile(profile, -37.5)
    with pytest.raises(ValueError, match="sampled support"):
        seismic.catalog.edit(1, [(seismic.profile.key_at(0), signed_pick)])
    wrong_channel = TraceKey(SourceIdentity(profile.source.sha256, "air:ad2"), profile.record_ids[0])
    with pytest.raises(ValueError, match="original source/channel"):
        history.apply("Foreign pick", lambda c: c.edit(1, [(wrong_channel, Pick(0.))]))
    catalog = history.apply("Interpret Horizon", lambda c: c.edit(1, edits))
    reference = _reference(profile)
    project.set_surface_reference("reflex", reference, csv_sha256="b" * 64)
    save_project(project, path)
    restored_project = load_project(path, _load)
    restored = restored_project.entries[0]
    assert restored.catalog.get(1).picks == catalog.get(1).picks
    np.testing.assert_array_equal(restored.catalog.project(1)[0], [-75., -37.5, 0.])
    np.testing.assert_array_equal(restored.surface_reference.surface_ns, reference.surface_ns)
    np.testing.assert_array_equal(restored.profile.amplitudes, profile.amplitudes)
    assert restored.profile.source == profile.source
    assert restored.path.read_bytes() == b"airborne source"

    epick = tmp_path / "flight.epick"
    save_picking(catalog, epick)
    assert load_picking(restored.profile, epick).get(1).picks == catalog.get(1).picks
    foreign_profile = _profile(entry.path, Modality.AIRBORNE, "air:ad2")
    with pytest.raises(ValueError, match="another source"):
        load_picking(foreign_profile, epick)
    save_picking(catalog, epick, horizon_id=1)
    imported = load_picking(restored.profile, epick, current=restored.catalog)
    assert imported.active_id == 2
    assert imported.get(2).picks == catalog.get(1).picks


def test_airborne_smart_picks_preserve_native_time_and_gaps():
    time = np.arange(-40., 40., 2.)
    amplitudes = np.zeros((len(time), 11), dtype=np.float32)
    amplitudes[15, :] = -4.
    mask = np.ones_like(amplitudes, dtype=bool)
    mask[:, 5] = False
    profile = Profile(source=SourceIdentity("b" * 64, "air:reflex:00r"), modality=Modality.AIRBORNE,
                      amplitudes=amplitudes, amplitude_unit="counts", valid_mask=mask,
                      record_ids=np.arange(10, 21), sample_axes=[Axis("two_way_time", time, "ns")])
    picks = smart_anchors(profile, [(1, 15), (9, 15)])
    catalog = apply_updates(PickingCatalog(profile), 1, picks)
    values, provenance, _ = catalog.project(1)
    np.testing.assert_array_equal(values, [np.nan, -10., -10., -10., -10., np.nan,
                                           -10., -10., -10., -10., np.nan])
    assert provenance[1] is Provenance.MANUAL
    assert provenance[2] is Provenance.SMART


@pytest.mark.parametrize("csv_digest", [None, "b" * 64])
def test_surface_roundtrip_and_legacy_air_reference(tmp_path, entries, csv_digest):
    project = Project(entries)
    profile = entries[0].profile
    nadir = AirReference(0., .3, "User declared datum")
    project.set_air_reference("air", nadir)
    path = save_project(project, tmp_path / "project.echo")
    assert json.loads(path.read_bytes())["schema"] == 6
    legacy = load_project(path, _load)
    assert legacy.surface_reference("air") is None
    assert legacy.air_reference("air") == nadir

    reference = _reference(profile)
    project.set_surface_reference("air", reference, csv_sha256=csv_digest)
    save_project(project, path)
    saved = json.loads(path.read_bytes())
    assert saved["schema"] == 7
    row = saved["profiles"][0]["surface_reference"]
    assert row["picks"] == [[15, 132.5], [20, None], [3, 110.25]]
    assert row.get("csv_sha256") == csv_digest
    assert ("csv_sha256" in row) == (csv_digest is not None)

    loaded = load_project(path, _load)
    assert loaded.surface_reference("air").trace_keys == reference.trace_keys
    np.testing.assert_array_equal(loaded.surface_reference("air").surface_ns, reference.surface_ns)
    assert loaded.entries[0].surface_csv_sha256 == csv_digest
    assert loaded.entries[0].profile.amplitudes.tobytes() == profile.amplitudes.tobytes()
    assert loaded.entries[0].profile.record_ids.tobytes() == profile.record_ids.tobytes()
    assert loaded.air_reference("air") == nadir
    assert loaded.surface_reference("other") is None
    assert entries[0].path.read_bytes() == b"airborne source"


@pytest.mark.parametrize("change", [
    {"stream": "air:ad2"}, {"sha256": "0" * 64}, {"unit": "ms"},
    {"reference": "surface"}, {"picks": [[15, 10], [15, 12], [20, None]]},
    {"picks": [[999, 10], [3, 12], [20, None]]}, {"picks": [[15, 10]]},
    {"picks": [[15, "10"], [3, 12], [20, None]]},
    {"picks": [[15, True], [3, 12], [20, None]]},
    {"picks": [[15, np.inf], [3, 12], [20, None]]},
    {"csv_sha256": "bogus"}, {"csv_sha256": None},
])
def test_rejects_invalid_surface_manifest(tmp_path, entries, change):
    project = Project(entries)
    project.set_surface_reference("air", _reference(entries[0].profile))
    path = save_project(project, tmp_path / "project.echo")
    manifest = json.loads(path.read_bytes())
    manifest["profiles"][0]["surface_reference"].update(change)
    path.write_text(json.dumps(manifest))
    with pytest.raises(ProjectError):
        load_project(path, _load)


def test_rejects_foreign_references_without_changing_entry(entries):
    project = Project(entries)
    reference = _reference(entries[0].profile)
    project.set_surface_reference("air", reference)
    with pytest.raises(ValueError, match="airborne"):
        project.set_surface_reference("other", reference)
    key = reference.trace_keys[0]
    for foreign_key in (
        TraceKey(SourceIdentity(key.source.sha256, "air:ad2"), key.record),
        TraceKey(SourceIdentity("0" * 64, key.source.stream), key.record),
    ):
        foreign = SurfaceReference([TraceKey(foreign_key.source, k.record) for k in reference.trace_keys],
                                   reference.surface_ns)
        with pytest.raises(ValueError, match="original trace"):
            project.set_surface_reference("air", foreign)
    with pytest.raises(ValueError, match="original trace"):
        project.set_surface_reference("air", SurfaceReference([key], [123.]))
    assert project.surface_reference("air") is reference


def test_append_removal_and_clear_keep_surface_state_per_entry(tmp_path, entries):
    incoming = Project([entries[0]])
    reference = _reference(entries[0].profile)
    digest = "d" * 64
    incoming.set_surface_reference("air", reference, csv_sha256=digest)
    active = Project([entries[1]])
    active.append_entries(incoming.entries)
    assert active.surface_reference("air") is reference
    assert active.entries[1].surface_csv_sha256 == digest

    active.remove_entries(["air"])
    with pytest.raises(ValueError, match="Unknown profile"):
        active.surface_reference("air")
    active.append_entries([entries[0]])
    assert active.surface_reference("air") is None
    active.set_surface_reference("air", reference, csv_sha256=digest)
    active.set_surface_reference("air", None)
    assert active.entries[1].surface_csv_sha256 is None
    path = save_project(active, tmp_path / "cleared.echo")
    assert json.loads(path.read_bytes())["schema"] == 4
