# v0.60.38 — Medición y exageración vertical 3D

Una medición 3D completada se conserva al cambiar la exageración vertical: se redibujan sus extremos a partir de las coordenadas métricas y la distancia no cambia. Si hay un primer punto pendiente, se cancela esa selección incompleta para no mezclar dos escalas, sin borrar una medición anterior completa. Los cambios de visibilidad, referencia u otra geometría siguen invalidando la medición. La exportación conserva la medida en el marco de escena; actualmente el exportador rechaza explícitamente un origen de escala distinto de cero, que el visor no usa.

Se ejecutaron 15 pruebas de referencia antes del cambio y 23 posteriores de medición, exportación e importación. Entre ellas se comprobaron el cambio de escala, la selección incompleta, un origen de escala distinto de cero en el cálculo interactivo y la lectura de la medición exportada sin modificar sus coordenadas métricas. La validación de un DEM y textura públicos se documenta por separado en `validacion_dem_publico_06037.md`. No se ha establecido una colocación vertical absoluta para perfiles reales.

Una regresión adicional de actualización, cámara, referencias verticales, nivel de agua y selector 2D terminó con 31 pruebas aprobadas; se configuraron datos RSD y sísmicos reales. Pyqtgraph emitió una advertencia de desconexión al cierre.

El portable pasó la verificación Windows, el diagnóstico de framebuffer sintético y la prueba de comunicación del proceso 3D. La interacción de medición se comprobó desde el código fuente con Qt/VTK; no se probó manualmente en el ejecutable ni en otro equipo. El diagnóstico no valida la presentación del compositor de escritorio.
