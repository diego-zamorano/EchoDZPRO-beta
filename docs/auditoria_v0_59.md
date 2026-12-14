# Auditoría 2D v0.59 — en curso

## Alcance

Revisión conjunta de Traditional, ClearVu, SideVu, sísmica, GPR y radar aéreo antes de solicitar la aceptación 2D y avanzar al visor 3D. La aprobación posterior del usuario incorporó GPR y radar aéreo al alcance; la exclusión de radar en documentos anteriores es histórica.

## Ejecución actual

En Windows con Python 3.13.5 y Qt nativo, las pruebas focalizadas actuales de fuentes reales, GPS ReflexW, radar aéreo ReflexW, exportación aérea y exportación GPR aprobaron 31 casos. Esta ejecución no sustituye la regresión acumulada ni la validación final de una distribución v0.59.

Los cotejos actuales de RSD y Dickson contra las referencias locales aprobaron otros 10 casos. Los ZIP finales de v0.49 a v0.58 coinciden con sus manifiestos SHA-256. Las pruebas de arranque de una compilación no equivalen a la aceptación de la candidata en un equipo limpio.

## Aspectos que requieren interpretación prudente

- SideVu de tres bytes conserva la vista histórica de 16 bits. La interpretación física completa de los tres bytes no está validada.
- La correspondencia física traza a traza entre algunos BIN y CSV aéreos no cuenta con una referencia independiente. La selección explícita de un CSV no prueba esa correspondencia.
- Los retardos individuales de los productos ReflexW procesados se conservan sin aplicar. El significado físico del relleno aún requiere verificación.
- La posición real de la superficie, la elevación estimada y la referencia vertical de la campaña aérea requieren validación independiente. Los ejemplos de superficie usados en las pruebas son sintéticos.
- La vista superficial usa vecino más próximo para representar amplitudes y no cambia la matriz de origen. Los filtros espaciales y las deconvoluciones aéreas no están habilitados en v0.58.
- Los resultados de Smart Picking y filtros frente a datos o referencias concretas no demuestran paridad general ni interpretación geológica.

La regresión acumulada sobre copia fija en Windows, Python 3.13.5 y Qt nativo aprobó 1110 pruebas en 294.61 s. La compilación y la demostración extraída superaron su smoke test. El ejecutable coincidió con el código fuente al decodificar tres RSD y un TXT sísmico, con hashes originales conservados. La candidata no ha sido validada en un equipo limpio distinto ni aceptada por el usuario. No avanzar al visor 3D antes de esa aceptación.
