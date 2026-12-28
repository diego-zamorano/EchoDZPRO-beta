"""Export the Qt-hosted VTK viewport as a bounded, annotated PNG image."""
from pathlib import Path

from PySide6.QtCore import QIODevice, QRect, Qt, QSaveFile
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter


def capture_viewport_image(render_window, caption, *, scale=2, max_pixels=16_000_000):
    """Capture the visible scene and its reference caption on the GUI thread.

    The visual image is not georeferenced or a substitute for scene export.
    The caption is both visible and stored as PNG text. Scale is reduced when
    necessary to fit the pixel budget; an oversized native viewport is refused.
    """
    if type(scale) is not int or not 1 <= scale <= 4 or type(max_pixels) is not int or max_pixels < 1:
        raise ValueError('Invalid image capture budget or scale.')
    width,height=map(int,render_window.GetSize())
    if width < 1 or height < 1 or width*height > max_pixels:
        raise ValueError('The 3D viewport is unavailable or exceeds the image budget.')
    while scale > 1 and width*height*scale*scale > max_pixels:
        scale-=1
    text=' '.join(str(caption).split())
    if not text or len(text)>4000:
        raise ValueError('A concise description of the image reference is required.')
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
    render_window.Render()
    capture=vtkWindowToImageFilter()
    capture.SetInput(render_window);capture.SetInputBufferTypeToRGB()
    capture.ReadFrontBufferOff();capture.SetScale(scale);capture.Update()
    output=capture.GetOutput();w,h,_=map(int,output.GetDimensions())
    scalars=output.GetPointData().GetScalars()
    if (w,h)!=(width*scale,height*scale) or scalars is None:
        raise RuntimeError('The complete 3D viewport could not be captured.')
    data=np.ascontiguousarray(vtk_to_numpy(scalars).reshape(h,w,3))
    image=QImage(data.data,w,h,w*3,QImage.Format.Format_RGB888).copy().mirrored(False,True)
    font=QFont('Arial',max(9,10*scale))
    metrics=QFontMetrics(font)
    margin=8*scale
    bounds=metrics.boundingRect(QRect(0,0,max(1,w-2*margin),10000),
                                Qt.AlignmentFlag.AlignLeft|Qt.TextFlag.TextWordWrap,text)
    footer=max(metrics.height(),bounds.height())+2*margin
    if w*(h+footer)>max_pixels+2_000_000:
        raise ValueError('The caption exceeds the image memory budget.')
    final=QImage(w,h+footer,QImage.Format.Format_RGB888)
    if final.isNull():raise MemoryError('Could not allocate the 3D image.')
    final.fill(QColor('#101820'))
    painter=QPainter(final)
    try:
        painter.drawImage(0,0,image);painter.setFont(font);painter.setPen(QColor('white'))
        painter.drawText(QRect(margin,h+margin,w-2*margin,footer-2*margin),
                         Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop|Qt.TextFlag.TextWordWrap,text)
    finally:painter.end()
    final.setText('Description',text)
    return final,w,h,scale


def save_viewport_png(render_window, path, caption, *, scale=2, max_pixels=16_000_000):
    """Capture and atomically write a reference-labelled 3D PNG."""
    final,w,h,scale=capture_viewport_image(render_window,caption,scale=scale,max_pixels=max_pixels)
    destination=QSaveFile(str(Path(path)))
    if not destination.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError('Could not open the image destination: '+destination.errorString())
    if not final.save(destination,'PNG'):
        destination.cancelWriting();raise OSError('Could not encode the 3D image.')
    if not destination.commit():raise OSError('Could not save the 3D image: '+destination.errorString())
    return w,h,scale
