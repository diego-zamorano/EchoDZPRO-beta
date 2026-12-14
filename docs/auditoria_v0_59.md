# Auditoría 2D v0.59 — en curso

## Alcance

Revisión conjunta de Traditional, ClearVu, SideVu, sísmica, GPR y radar aéreo antes de solicitar la aceptación 2D y avanzar al visor 3D. La aprobación posterior del usuario incorporó GPR y radar aéreo al alcance; la exclusión de radar en documentos anteriores es histórica.

## Ejecución actual

En Windows con Python 3.13.5 y Qt nativo, las pruebas focalizadas actuales de fuentes reales, GPS ReflexW, radar aéreo ReflexW, exportación aérea y exportación GPR aprobaron 31 casos. Esta ejecución no sustituye la regresión acumulada ni la validación final de una distribución v0.59.

Los cotejos actuales de RSD y Dickson contra las referencias locales aprobaron otros 10 casos. Los ZIP finales de v0.49 a v0.58 coinciden con sus manifiestos SHA-256. Las pruebas de arranque de una compilación no equivalen a la aceptación de la candidata en un equipo limpio.

Después de empaquetar la candidata se verificó también la exportación y relectura NPZ de tres trazas reordenadas del T14 procesado. Las cabeceras, retardos e identificadores coincidieron con las trazas de entrada y el SHA-256 del archivo de adquisición permaneció sin cambios. La prueba verifica trazabilidad, no el significado físico de los retardos.

La revisión posterior detectó una cabecera SEG-Y propia que podía pasar por externa al dañarse, una lectura de metadatos extendidos mayor que el límite por bloque y una carrera durante el guardado de proyectos. Se corrigieron en desarrollo y pasaron 83 pruebas focalizadas en Windows. En un AD1 local de 104 MB, dos guardados medidos tomaron 0,745 y 0,713 s antes de la revalidación adicional, y 0,870 y 0,893 s después. Esta medición no predice rendimiento en otros equipos o archivos.

## Aspectos que requieren interpretación prudente

- SideVu de tres bytes conserva la vista histórica de 16 bits. La interpretación física completa de los tres bytes no está validada.
- La correspondencia física traza a traza entre algunos BIN y CSV aéreos no cuenta con una referencia independiente. La selección explícita de un CSV no prueba esa correspondencia.
- Los retardos individuales de los productos ReflexW procesados se conservan sin aplicar. El significado físico del relleno aún requiere verificación.
- La posición real de la superficie, la elevación estimada y la referencia vertical de la campaña aérea requieren validación independiente. Los ejemplos de superficie usados en las pruebas son sintéticos.
- La vista superficial usa vecino más próximo para representar amplitudes y no cambia la matriz de origen. Los filtros espaciales y las deconvoluciones aéreas no están habilitados en v0.58.
- Los resultados de Smart Picking y filtros frente a datos o referencias concretas no demuestran paridad general ni interpretación geológica.

La regresión acumulada de v0.59 aprobó 1110 pruebas. La nueva copia fija v0.59.1 RC2, con las correcciones de SEG-Y y guardado, aprobó 1114 pruebas en 283.45 s en Windows, Python 3.13.5 y Qt nativo. Su compilación y demostración extraída superaron las pruebas de arranque. La candidata no ha sido validada en un equipo limpio distinto ni aceptada por el usuario. No avanzar al visor 3D antes de esa aceptación.

La comparación de la candidata extraída con su código fuente produjo resúmenes idénticos para tres RSD y un TXT de Dickson, conservando los SHA-256 de los cuatro archivos de adquisición.
