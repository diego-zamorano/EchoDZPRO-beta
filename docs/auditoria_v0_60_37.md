# v0.60.37 — Medición en exportación de escena 3D

La medición 3D completada y visible se exporta como una línea y una etiqueta de punto medio dentro del archivo de intercambio de escena. Los extremos están en coordenadas métricas del marco de la escena, con referencia vertical y procedencia; la exageración visual se almacena separadamente en la matriz. Una medición incompleta no se exporta. Al reabrir el ZIP es geometría de lectura, no una medición editable, y no recupera los datos de adquisición ni convierte datums.

Antes del cambio pasaron 16 pruebas de exportación, importación y medición. Después pasaron 17, incluida la lectura del archivo exportado, coordenadas de extremos, etiqueta, referencia y cambio posterior de exageración sin modificar los datos. El visor y las interpretaciones siguen siendo experimentales.

La regresión adicional de exportación VTP, actualización, superficies y selector 2D registró 31 aprobaciones con RSD y sísmica reales configurados. Pyqtgraph emitió una advertencia de desconexión al cerrar. Un primer intento de la batería inicial no se ejecutó por nombrar un archivo de prueba inexistente; se corrigió el comando.

La descripción general de coordenadas del manifiesto distingue los metros del marco de escena usados por las mediciones de los metros nativos de las demás capas. Después de este ajuste pasaron 16 pruebas adicionales de exportación e importación. La primera compilación quedó desactualizada por el ajuste y la comprobación de coherencia del empaquetado la rechazó; se generó una compilación nueva.

El portable recompilado pasó la verificación Windows, el diagnóstico de framebuffer sintético y la prueba de inicio y comunicación del proceso 3D. La exportación de la medición se verificó en el código fuente con Qt y VTK; no se probó interactivamente en el ejecutable empaquetado ni en otro equipo, y el diagnóstico no comprueba el compositor de escritorio.
