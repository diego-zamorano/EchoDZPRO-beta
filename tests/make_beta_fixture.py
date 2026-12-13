"""Build a portable, synthetic project for independent Windows acceptance."""
from pathlib import Path
import sys
from echodzpro import __version__
import numpy as np
from test_rsd_index import fields, head, v, u
from echodzpro.readers.rsd_project import import_many, reopen_rsd
from echodzpro.projects import save_project


def make(folder):
    if not folder.name.isascii() or not folder.name.isalnum():
        raise ValueError("Use an alphanumeric demo folder name for Windows batch files.")
    folder.mkdir()
    for name in ("Comprobar.bat", "LEEME.txt"):
        template = (Path(__file__).parent / "beta048" / name).read_text(encoding="utf8")
        text = template.replace("Demo048", folder.name).replace("v0.48", "v"+__version__)
        text = text.replace("Extrae la beta completa. Extrae este ZIP dentro de la carpeta que contiene",
                            "Extrae el ZIP completo y localiza la carpeta que contiene")
        if name == "LEEME.txt":
            text += "\nEn Synthetic.RSD abre View > Compare RSD channels y mueve el cursor sobre el perfil. Comprueba que se muestran cuatro canales.\n"
        (folder / name).write_text(text,encoding="utf8",newline="\r\n")
    rsd, txt = folder / "Synthetic.RSD", folder / "Reflector.txt"
    samples = np.arange(256)
    with rsd.open("wb") as acoustic, txt.open("w",encoding="ascii") as seismic:
        acoustic.write(head())
        seismic.write("SAMPLERATE 8000\n")
        for i in range(128):
            centre = 90 + 20*np.cos(i*np.pi/64)
            for channel, beam in [(20,1),(9,4),(11,2),(13,3)]:
                counts = 50000*np.exp(-((samples-centre-beam)/4)**2)
                body = fields([(0,v(channel)),(12,v(beam)),(7,u(256)),
                               (1,v(8000)),(3,v(0)),(4,v(24000))]) + counts.astype("<u2").tobytes()
                prefix = fields([(0,u(0xB7E9DA86)),(4,u(len(body))),(5,u(i*100))])+bytes(4)
                acoustic.write(prefix+body+u(0xF98EACBC)+u(len(prefix)+len(body)+12)+u(0))
            delta = samples-centre
            wave = 16000*np.cos(delta*.4)*np.exp(-(delta/10)**2)
            payload = (wave.astype(np.int32)*65536).astype(">i4").tobytes().hex()
            seismic.write(f"TRAZA S4500.0000 W07500.{i:04d} Z0.00 UTC1200{i//10:02d} 0x{payload}\n")
    project = import_many([rsd,txt],mixed=True).project
    saved = save_project(project,folder/"Demo.echo")
    reopened = reopen_rsd(saved,mixed=True).project
    assert len(reopened.entries) == 5
    for a,b in zip(project.entries,reopened.entries,strict=True):
        assert a.profile.source == b.profile.source
        np.testing.assert_array_equal(a.profile.amplitudes,b.profile.amplitudes)
        print(a.profile.modality, a.profile.amplitudes.shape)


if __name__ == "__main__":
    make(Path(sys.argv[1]).resolve())
