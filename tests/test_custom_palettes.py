import hashlib
import json
import numpy as np
import pytest
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from echodzpro.exports import rgba
from echodzpro.ui import palettes


def test_inferno_exact_reference_and_inverse():
    lut=palettes.palette('Inferno')
    assert lut.shape == (256,3) and lut.dtype == np.uint8
    assert hashlib.sha256(lut.tobytes()).hexdigest() == 'e24e8bd38b972989f64c42856b2b274df5ada3a62bc01bf8e83500a2ea938ad4'
    np.testing.assert_array_equal(palettes.palette('Inferno', True),lut[::-1])


def test_inferno_supplied_reference_image(tmp_path):
    import io
    import os
    from zipfile import ZipFile
    from PIL import Image
    reference=os.environ.get('ECHODZPRO_INFERNO_REFERENCE')
    if not reference:
        pytest.skip('Inferno reference ZIP not configured')
    with ZipFile(reference) as archive:
        from echodzpro.palette_import import read_palette
        for name in ('Inferno_RGB.json','Inferno_RGB.csv'):
            path=tmp_path/name; path.write_bytes(archive.read(name))
            np.testing.assert_array_equal(read_palette(path),palettes.palette('Inferno'))
        data=np.load(io.BytesIO(archive.read('Muestras.npz')),allow_pickle=False)
        index=np.clip((data['intensidad'].astype(float)-17200)/75,0,255).astype(np.uint8)
        np.testing.assert_array_equal(index,data['indice_paleta'])
        result=palettes.palette('Inferno')[index]
        result[~data['valido']]=[12,26,35]
        expected=np.asarray(Image.open(io.BytesIO(archive.read('SideVu_sin_anotaciones.png'))).convert('RGB'))
        np.testing.assert_array_equal(result,expected)


def test_custom_palette_persistence_and_export(tmp_path, monkeypatch):
    import subprocess,sys
    monkeypatch.setenv('ECHODZPRO_PALETTE_DIRECTORY',str(tmp_path/'store'))
    lut=np.array([[i,255-i,i//2] for i in range(256)],dtype=np.uint8)
    source=tmp_path/'source.json'; source.write_text(json.dumps(lut.tolist()))
    palettes.import_palette(source,'Mi paleta')
    assert 'Mi paleta' in palettes.palette_names()
    np.testing.assert_array_equal(palettes.palette('Mi paleta'),lut)
    with pytest.raises(ValueError): palettes.import_palette(source,'mi PALETA')
    palettes._CUSTOM.clear()
    palettes.load_custom_palettes()
    np.testing.assert_array_equal(palettes.palette('Mi paleta',True),lut[::-1])
    run=subprocess.run([sys.executable,'-c',
        "from echodzpro.ui.palettes import palette_names,palette; "
        "assert 'Mi paleta' in palette_names(); assert tuple(palette('Mi paleta')[0]) == (0,255,0)"],
        capture_output=True,text=True)
    assert run.returncode==0, run.stderr
    actual=rgba(np.array([[0.,1.]]),'Mi paleta',(0.,1.))
    np.testing.assert_array_equal(actual[0,:,:3],lut[[0,255]])


def test_invalid_files_and_builtin_name_preserve_registry(tmp_path,monkeypatch):
    monkeypatch.setenv('ECHODZPRO_PALETTE_DIRECTORY',str(tmp_path/'store'))
    bad=tmp_path/'bad.json'; bad.write_text('[1,2,3]')
    before=palettes.palette_names()
    with pytest.raises(ValueError): palettes.import_palette(bad,'Bad')
    with pytest.raises(ValueError): palettes.import_palette(bad,'inferno')
    assert palettes.palette_names()==before
    assert not (tmp_path/'store').exists()


def test_import_through_palette_control_and_lock(tmp_path,qtbot,monkeypatch):
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    monkeypatch.setenv('ECHODZPRO_PALETTE_DIRECTORY',str(tmp_path/'store'))
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    lut=np.array([[i,0,255-i] for i in range(256)],dtype=np.uint8)
    source=tmp_path/'sample.csv'
    source.write_text('index,R,G,B\n'+''.join(f'{i},{i},0,{255-i}\n' for i in range(256)))
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *a,**kw:(str(source),''))
    monkeypatch.setattr(QInputDialog,'getText',lambda *a,**kw:('Prueba',True))
    monkeypatch.setattr(QMessageBox,'warning',lambda *a,**kw:pytest.fail(str(a)))
    w=MainWindow(); qtbot.addWidget(w); control=w.palette_control
    control.import_button.click()
    assert control.combo.currentText()=='Prueba'
    np.testing.assert_array_equal(w.plot.image.lut,lut)
    control.inverse.setChecked(True)
    np.testing.assert_array_equal(w.plot.image.lut,lut[::-1])
    control.set_locked(True)
    assert not control.import_button.isEnabled()
    control.import_file()
    assert len(list((tmp_path/'store').glob('*.json')))==1
