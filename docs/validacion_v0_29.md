# EchoDZPRO v0.29 — Auditoría parcial de Seismics y regresión RSD

12 de diciembre de 2026. Candidata de investigación. Puerta .29 abierta.

## Resultados de Windows

Windows 11 Home, Python 3.13.5 x64, PySide6 6.8.3, NumPy 2.3.5, SciPy 1.17.0 y MATLAB R2026a Update 3. Se partió del commit 067148e. Se usó python -m pytest -q --tb=short con QT_QPA_PLATFORM=offscreen y PYTEST_QT_API=pyside6. ECHODZPRO_TEST_TXT apunta al TXT Dickson merged_cut2, ECHODZPRO_TEST_RSD al RSD 1523 y ECHODZPRO_MATLAB_REFERENCE al ZIP original v3.122.

- Suite acumulada de 689 casos aprobados en 65,10 s, sin omisiones ni fallos. Quedan 44 advertencias de conversión de array a escalar en pyproj con NumPy.
- Arranque --smoke-gui y cinco casos de regresión aprobados con Qt nativo. Se retuvieron las referencias QAction de la barra para evitar accesos a QMenu eliminado. Se corrigieron pruebas obsoletas sobre la ubicación del borrador de picking y la disponibilidad de Cut y Merge.
- ClearVu se identifica por ID, dado que la posición 1 puede ser Traditional. Se comprobó el retorno al canal tras cambiar de archivo. La prueba de créditos declara UTF-8. El visor no debe ampliar perfiles cortos a 2048 columnas. Se probaron 2037, 2048 y 2053 trazas.
- Cuatro pruebas reales adicionales con LV06.RSD aprobadas. No se suman al total. La comprobación de inventario verificó 948 módulos MATLAB, 101 requisitos y 31 filtros. Tras anotar la matriz se repitieron sus ocho pruebas, todas aprobadas.

## Comprobaciones independientes

- TXT de Dickson a 8000 Hz. readBubblesTXTSeismic de SonarDZPRO produjo 3920 por 2037 valores. Igualdad numérica completa de las amplitudes y de los identificadores en Python. seismicAGCGain con ventana de 10 ms y límite 3 dio diferencia máxima absoluta cero en todo el perfil. No se extrapola a otros parámetros o representaciones de palabra.
- SEG-Y de Dickson con formato 1 IBM big-endian, 7920 por 1701 y 125 microsegundos. Se leyeron independientemente en MATLAB las palabras de 32 bits con signo, exponente en base 16 con exceso 64 y fracción de 24 bits. Se usó el escalar de la cabecera de traza y las coordenadas fuente. Diferencia máxima cero en amplitudes y XY. EPSG:32718 fue indicado por el responsable del proyecto. No se ejecutó el lector SEG-Y del legado.
- BIN provisional de 7920 por 8287. Igualdad con lectura directa Float32 little-endian por traza. El tamaño y la lectura no certifican frecuencia de 8000 Hz ni geometría. CSV UTM sin cabecera con cuarta columna de 1 a 8287. No se vinculó al BIN porque el lector CSV actual requiere campos geográficos con nombres. Las matrices BIN y SEG-Y mantuvieron sus hashes tras aplicar AGC a una de cada 100 trazas.

## Pendientes de aceptación

Faltan el RSD histórico 1254, DAT/PAR y 01T/01R. Confirmar los parámetros BIN, el vínculo con CSV UTM y el significado de la tercera columna. Ampliar la comparación MATLAB a otros filtros, ganancias y modalidades RSD, en particular SideVu. Completar la inspección manual de navegación, mapas y exportaciones con datos reales, memoria y cancelación en sesiones prolongadas. No se evaluó el instalador ni se distribuyen adquisiciones.
