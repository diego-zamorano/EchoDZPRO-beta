# EchoDZPRO 0.60.55 — árbol y medición 3D

El menú contextual de cada capa permite enfocarla y mostrarla u ocultarla.
En el visor activo las cortinas incluyen recorte y se conserva exportación
VTP nativa; las escenas reabiertas son de solo lectura. Las reglas anteriores
de visibilidad y de separación de referencias se mantienen.

La regresión de capas, cámara, exportación y recorte aprobó 27 pruebas; dos
pruebas reales fueron omitidas en esa ejecución y luego se ejecutaron junto
a las capas: 13 pruebas aprobadas con RSD y sísmica reales. Una prueba
focalizada adicional verificó la apertura y cancelación de recorte desde el
menú contextual. El ejecutable debe validarse en otros equipos.

Medición inicial en este equipo: escena RSD reducida, cortina original de
9.984 puntos, framebuffer 913 × 704, 80 rotaciones: mediana 3,48 ms y p95
4,17 ms por llamada de render y procesamiento de eventos Qt; carga de archivo
214 ms y apertura aproximada de ventana 1.296 ms. No mide latencia de ratón,
completado de GPU ni compositor. No demuestra paridad con OpendTect ni cubre
DEM y escenas grandes. El script reproducible es diagnostics/benchmark_3d_scene.py.
