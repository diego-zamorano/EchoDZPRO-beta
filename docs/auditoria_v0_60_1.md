# v0.60.1 — Visor 3D experimental

Se agregan controles de visibilidad y opacidad, cortinas sísmicas de amplitud
ORIGINAL, terreno local o Copernicus, imagen Esri y colocación vertical
documentada. Las cortinas usan el ajuste de velocidad constante de cada perfil;
el modelo de dos velocidades se omite expresamente. El origen vertical cero es
relativo, no implica nivel de agua, y solo se superpone al terreno al indicar
una altura y datum común con su procedencia. Sustituir el DEM invalida esa
colocación. Copernicus es un modelo de superficie EGM2008, no batimetría.

Pruebas ejecutadas en Windows: 75 pruebas 3D aprobadas con VTK, RSD y TXT reales
configurados; el TXT real se verificó también en una ventana VTK con el hash
original intacto. Un perfil completo de 3.920 muestras por 2.037 trazas produjo
una cortina de 9.936 vértices en 1,26 s incluyendo lectura en este equipo.
La regresión 2D anterior aprobó 1.500 pruebas y omitió 76 sin datos o ajustes.
Se verificó el cierre del proceso 3D sin errores wglMakeCurrent en stderr.

La descarga Esri se probó para la zona de Dickson; las pruebas integradas de
Copernicus usan red simulada. Se observó disponibilidad HTTP, pero no se ha
validado una tesela real en el visor. Imágenes satelitales se interpolan en
vértices del DEM. Radar, SideVu, picking y capas procesadas aún no tienen
visualización 3D; no se ha aceptado esta versión como visor 3D completo.
El ejecutable empaquetado abrió una cortina sintética en el proceso 3D y cerró
correctamente sin Python en las variables de entorno. La verificación portátil
de filtros, CRS, GeoTIFF, RSD, radar y GUI pasó en el equipo de desarrollo.
No sustituye una prueba en una segunda instalación Windows limpia ni valida
una tesela Copernicus real dentro del visor.
