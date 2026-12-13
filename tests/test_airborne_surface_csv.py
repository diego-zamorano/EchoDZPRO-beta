import hashlib
import numpy as np
import pytest
from echodzpro.readers.airborne import read_airborne
from echodzpro.readers.airborne_surface_csv import read_surface_csv
from echodzpro.readers.io import CancellationToken, Cancelled, InvalidRecording


def test_surface_csv_identity_missing_and_integrity(tmp_path):
    data=tmp_path/"line.ad1.bin"
    np.arange(24,dtype="<f4").tofile(data)
    profile=read_airborne(data,samples=8,dt_ns=2.5)
    path=tmp_path/"picks.csv"
    path.write_text("trace,surface_ns\n3,12.5\n1,10\n2,\n")
    reference,digest=read_surface_csv(path,profile)
    np.testing.assert_allclose(reference.surface_ns,[10,np.nan,12.5],equal_nan=True)
    assert digest==hashlib.sha256(path.read_bytes()).hexdigest()
    assert reference.trace_keys==tuple(profile.key_at(i) for i in range(3))
    for contents in ("trace,surface_ns\n1,10\n1,11\n",
                     "trace,surface_ns\n4,10\n",
                     "trace,surface_ns\n1,inf\n",
                     "x,y\n1,10\n"):
        path.write_text(contents)
        with pytest.raises(InvalidRecording):
            read_surface_csv(path,profile)
    token=CancellationToken()
    token.cancel()
    with pytest.raises(Cancelled):
        read_surface_csv(path,profile,token=token)


def test_surface_csv_rejects_truncated_quoted_time(tmp_path):
    data = tmp_path / "line.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    profile = read_airborne(data, samples=8, dt_ns=2.5)
    path = tmp_path / "picks.csv"
    path.write_text('trace,surface_ns\n1,"2.5')
    with pytest.raises(InvalidRecording, match="Malformed surface CSV at line 2"):
        read_surface_csv(path, profile)
