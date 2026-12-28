"""Measure source-build VTK render-call times for one exported 3D scene layer.

Example: python diagnostics/benchmark_3d_scene.py scene.zip "Traditional | ORIGINAL"
Times do not measure input-to-display latency or guaranteed GPU completion.
"""
import json
import statistics
import sys
import time
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from echodzpro.scene3d.archive_viewer import create_archive_window
from echodzpro.scene3d.import_scene import load_scene


def main(path, layer_name):
    started=time.perf_counter();manifest,parts=load_scene(Path(path));loaded=time.perf_counter()
    app=QApplication.instance() or QApplication([])
    window=create_archive_window(manifest,parts);window.resize(1280,800);window.show()
    window._vtk_widget.Initialize();app.processEvents()
    selected=[row for row in window._archive_rows if layer_name in row[0].text(0)]
    if len(selected)!=1:
        window.close();raise ValueError('Layer name must match exactly one layer.')
    for item,actor,_ in window._archive_rows:
        item.setCheckState(0,Qt.CheckState.Checked if item is selected[0][0] else Qt.CheckState.Unchecked)
    renderer=window._vtk_renderer;render=window._vtk_widget.GetRenderWindow()
    renderer.ResetCamera();renderer.ResetCameraClippingRange();render.Render();app.processEvents()
    ready=time.perf_counter()
    for _ in range(10):renderer.GetActiveCamera().Azimuth(.4);render.Render()
    values=[]
    for _ in range(80):
        start=time.perf_counter();renderer.GetActiveCamera().Azimuth(.4);render.Render();app.processEvents()
        values.append((time.perf_counter()-start)*1000)
    values.sort()
    result={'scope':'source build; VTK Render and Qt events, not end-to-end latency or GPU completion',
            'layer':selected[0][0].text(0),'visible_points':selected[0][1].GetMapper().GetInput().GetNumberOfPoints(),
            'frames':len(values),'scene_load_ms':round((loaded-started)*1000,1),
            'window_ready_ms':round((ready-loaded)*1000,1),'frame_ms_median':round(statistics.median(values),2),
            'frame_ms_p95':round(values[int(.95*len(values))-1],2),'frame_ms_max':round(max(values),2),
            'framebuffer':list(render.GetSize())}
    window.close();app.processEvents();print(json.dumps(result,ensure_ascii=True))


if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Usage: benchmark_3d_scene.py scene.zip "unique layer name"')
    main(*sys.argv[1:])
