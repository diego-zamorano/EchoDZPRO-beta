"""Compare MATLAB indexRSD output with native metadata in acquisition order."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest
from scipy.io import loadmat
from echodzpro.readers.rsd_decode import RSDRecording
from echodzpro.readers.rsd import EMPTY, KNOWN


def test_rsd_reference():
    if not os.getenv("ECHODZPRO_RSD_REFERENCE"):
        pytest.skip("Supply the indexRSD reference directory and RSD source directory")
    root = Path(os.environ["ECHODZPRO_RSD_REFERENCE"])
    files = sorted(Path(os.environ["ECHODZPRO_RSD_DIRECTORY"]).glob("*.RSD"))
    assert files
    for path in files:
        def digest():
            with path.open("rb") as f:
                return hashlib.file_digest(f, "sha256").hexdigest()
        expected = (root / (path.name + ".sha256")).read_text().strip()
        assert digest() == expected
        ref = loadmat(root / (path.name + ".mat"))
        recording = RSDRecording(path)
        rows = recording.index.records
        rows = rows[rows["status"] != EMPTY]
        assert not ref["unknown"].item() and np.all(rows["status"] == KNOWN)
        table = np.empty((len(rows), 11))
        for channel, beam in set(zip(rows["channel"], rows["beam"])):
            positions = np.flatnonzero((rows["channel"] == channel) & (rows["beam"] == beam))
            pulses = recording.iter_channel(int(channel), int(beam))
            counts = hashlib.sha256()
            widths = set()
            for i, pulse in zip(positions, pulses, strict=True):
                m = pulse.metadata
                widths.add(m.bytes_per_sample)
                data = pulse.words if m.bytes_per_sample == 2 else pulse.legacy_16bit_counts()
                counts.update(data.tobytes())
                table[i] = [None if m.time_ms is None else m.time_ms / 1000,
                            m.channel, m.beam, m.depth_m, m.range_start_m, m.range_end_m,
                            int(rows["payload_offset"][i]) + 1, m.samples,
                            m.latitude_deg, m.longitude_deg, m.record_offset + 1]
            group, = np.flatnonzero(np.all(ref["groups"] == [channel, beam], axis=1))
            assert counts.digest() == ref["hashes"][group].tobytes()
            print(path.name, channel, beam, widths, int(rows["samples"][positions].sum()))
        assert digest() == expected
        np.testing.assert_array_equal(table, ref["R"], err_msg=path.name)
        print(path.name, len(rows), "records matched")
