# v0.60.41 — Comparación de secciones 3D

Se pueden seleccionar hasta dos superficies visibles y compararlas en una misma línea de sección. Cada curva conserva su referencia, procedencia, huecos, ambigüedades y continuidad; el CSV contiene columnas independientes para ambas. No se calcula automáticamente espesor ni se presupone que representen un mismo horizonte. Una comparación de terreno y superficie requiere una colocación vertical común documentada; no se transforma ningún datum. Cuando el CRS es desconocido, el CSV documenta el origen local que se debe sumar a las coordenadas XY de la escena.

La batería acumulada anterior a los cambios obtuvo 301 aprobaciones y cuatro omisiones: conexión Esri con RSD real y tres pruebas públicas de red no configuradas en esa ejecución. Tras los cambios, 26 pruebas de secciones, superficies, terreno y mediciones aprobaron, incluida la comparación en Qt/VTK y CSV, diferencias de referencia, huecos distintos y cancelación. Una prueba adicional utilizó navegación y picking manual reales y una segunda superficie desplazada artificialmente; comprobó valores y hashes sin demostrar una interpretación geológica multiperfil. Pyqtgraph emitió una advertencia de desconexión al terminar parte de la batería anterior.

La repetición final de las 16 pruebas de secciones pasó e incluyó dos clics VTK sobre la escena sintética con dos superficies, la referencia común declarada y la exportación de ambas curvas. La selección de dos puntos y la disposición de las curvas no constituyen validación geológica ni una conversión de datum.

El portable pasó la verificación Windows, el diagnóstico de framebuffer sintético y la prueba de comunicación del proceso 3D. La comparación de secciones se probó con Qt/VTK desde el código fuente, no manualmente en el ejecutable ni en otro equipo; el diagnóstico no verifica la presentación del compositor de escritorio.

En la revisión final se reforzó la comprobación de EGM2008 para no aceptar abreviaturas ambiguas como si fueran el datum completo. Las 16 pruebas de sección volvieron a aprobar. La primera compilación quedó desactualizada tras ese ajuste y la comprobación de coherencia impidió empaquetarla; se generó otra compilación.

La compilación corregida también pasó la verificación Windows, el diagnóstico de framebuffer y la prueba de comunicación 3D. La comparación de secciones sigue pendiente de una prueba manual en el ejecutable y en otro equipo.
