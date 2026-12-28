# EchoDZPRO 0.60.60 — diagnóstico de exportación 3D

El diagnóstico `--check-3d-export`, independiente del renderizado gráfico,
crea una malla sintética con un hueco, aplica al actor una traslación y una
exageración vertical conocidas, exporta un GeoTIFF temporal y lo vuelve a leer.
Comprueba los valores físicos, la referencia horizontal, los metadatos y el
hueco. El archivo temporal se elimina al finalizar. El diagnóstico puede
ejecutarse en el mismo entorno empaquetado que utiliza el programa y no
necesita archivos del usuario ni conexión.

La prueba verifica una malla sintética y sus dependencias empaquetadas; no
certifica la corrección de datos de campo ni el datum de una superficie real.
La interacción completa del visor 3D y su aceptación siguen pendientes.

Regresión desde código fuente: 33 pruebas aprobadas y una omitida porque no se
configuraron dos rutas de RSD para esa ejecución. Incluye una prueba que altera
el GeoTIFF del diagnóstico y verifica que la lectura independiente falle.
