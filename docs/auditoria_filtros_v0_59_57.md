# Auditoría de filtros — EchoDZPRO v0.59.57

Esta revisión cubre el catálogo y las restricciones de Processing y ejecuta las pruebas indicadas abajo. **Implementado** significa que existe una ruta de código; no significa que esté validado para todos los archivos, parámetros o interpretaciones. No se modificó el código de la aplicación ni los datos originales. Se añadió una prueba optativa con RSD real.

## Matriz de disponibilidad

| Familia | Sísmica y SEG-Y sísmico | GPR | Radar aéreo | RSD Traditional, ClearVu y SideVu |
|---|---|---|---|---|
| Filtros 1D | DC, Dewow, FFT y Butterworth pasa banda/bajo/alto, notch, media, mediana y deconvolución spiking y predictiva | Equivalentes en MHz/ns | Equivalentes 1D salvo deconvolución | Media y mediana en muestras; no son filtros temporales de frecuencia acústica |
| Ganancias | Ganancia, desplazamiento, AGC, energía, función temporal, normalización y distancia | Ganancias, AGC, energía, normalización y distancia | Ganancias, AGC, energía, normalización y distancia; no Offset | Gain y Offset sobre la representación de intensidad |
| Espaciales/QC | Media, resta, apilado, fondo, diferencia, compensación de franjas, XY, taper y detección/interpolación de pérdidas; según geometría | Operadores compartidos 2D y selección de trazas; dependen de máscara y geometría | Filtros espaciales generales y menú QC no habilitados | No hay filtros espaciales 2D en Processing |
| Migración | Kirchhoff y suma de difracción; variantes para tiempo firmado según geometría | Kirchhoff y suma de difracción con geometría y velocidad GPR | Migración específica de dos medios, con superficie y parámetros explícitos | No corresponde a una migración de señales sísmicas |
| Filtros referidos a horizontes | Sí, sujetos al picking | No habilitados como en sísmica | No habilitados como en sísmica | No habilitados |

SEG-Y sísmico con retardos por traza tiene una lista de operaciones admitidas distinta a la de perfiles de tiempo uniforme. Incluye filtros 1D, determinadas ganancias, media/resta/diferencia 2D segmentadas por GPS y migraciones de tiempo firmado; otras operaciones se rechazan. La segmentación necesita CRS válido y un umbral de salto justificado para la adquisición. No se deben suponer huecos o posiciones faltantes.

## Hallazgos prioritarios

1. **Radar aéreo con recortes o retardos Reflex:** Energy decay y Gain function usan el tiempo relativo a la primera muestra almacenada; no incorporan un delay por traza. Esto puede ser una definición útil, pero no equivale a ganancia relativa al tiempo físico original. El diálogo no lo explica claramente. Antes de ampliar filtros dependientes del tiempo deben documentarse ambas referencias, comprobar la semántica real de los delay y añadir controles/pruebas. La migración aérea ya rechaza delays Reflex no validados.
2. **RSD filtrado y exportación:** la captura del visor y el procesamiento muestran las capas, pero las rutas `Acoustic display PNG` y las proyecciones SideVu en planta usan datos originales; la ventana de planta lo indica. La exportación por clic derecho de capas no está habilitada para RSD. Conviene hacer la distinción visible y añadir exportación de la capa cuando se verifique sin perder máscaras ni procedencia.
3. **SideVu de tres bytes:** el lector conserva los grupos originales y la vista/filtrado usa la interpretación heredada de palabras de 16 bits. La prueba numérica confirma consistencia con esa representación, no su validez física ni la calibración del transductor.
4. **Radar aéreo:** deconvolución y filtros 2D generales no están implementados para esta modalidad. No basta con habilitar acciones: se necesitan reglas y pruebas para límites de traza, NoData, posicionamiento, delay y procesamiento por bloques. La migración actual usa un modelo de dos medios con supuestos explícitos, no una corrección topográfica general.
5. **Cobertura científica:** las pruebas no demuestran equivalencia universal con MATLAB, ReflexW o verdad geológica. En particular faltan referencias independientes de distintos filtros y parámetros sobre radar aéreo real, RSD de otros equipos y SEG-Y con geometrías diversas.
6. **Uso por lotes:** se comprueba selección de archivos, rechazo de parámetros incompatibles, rollback y undo/redo. La migración aérea no ofrece el mismo alcance por lotes que otras operaciones; se debe comprobar cada destino antes de publicar.

## Pruebas ejecutadas en esta revisión

Las cifras son ejecuciones separadas y pueden compartir pruebas; no se suman como si fueran casos independientes.

| Registro | Resultado | Alcance |
|---|---:|---|
| `audit-filters-crosscut-05957.log` | 126 aprobadas | Aplicación por lotes, contraste, ejemplos/Info, cancelación espacial y espectro; principalmente sintéticas y GUI. |
| `audit-filters-seismic-05957.log` | 75 aprobadas | Procesamiento, ganancias y operaciones segmentadas/migración de tiempo firmado; incluye SEG-Y real de Lago Todos Los Santos para media segmentada independiente y Smart Picking con capa procesada. WGS84/50 m son hipótesis de prueba, no calibración verificada. |
| `audit-filters-radar-current.log` | 47 aprobadas, 1 omitida | GPR y radar aéreo: migración, filtros y productos; combina sintéticos y GPR real. La omisión requiere directorio Reflex no configurado. |
| `audit-filters-real-05957.log` | 9 aprobadas | Incluye pasabanda en sísmica real, matriz RSD de cuatro canales y comprobaciones GPR; no son nueve adquisiciones distintas. |
| `audit-filter-actual-gui-05957.log` | 2 aprobadas | Renderizado de sísmica real procesada y flujo GUI de GPR real con Dewow y eliminación de fondo. |

La nueva prueba `tests/test_real_sonar_filter_matrix.py`, configurada con `ECHODZPRO_TEST_RSD`, compara media y mediana de tres muestras seguidas de ganancia contra un cálculo independiente en tres trazas de cada uno de los cuatro canales de `12MAR24-1523-01.RSD`; verifica máscara y SHA-256 original. No compara todas las trazas ni valida la física de SideVu.

La regresión general anterior de v0.59.57 registró 1482 aprobadas y 68 omitidas; esa cifra no es una ejecución general nueva de esta auditoría. La prueba de archivos reales de sísmica, GPR y RSD usa únicamente los perfiles especificados en los respectivos tests. Una omisión no cuenta como aprobación.

## Orden de trabajo recomendado

1. Aclarar en la interfaz y en la ayuda la referencia temporal de las ganancias aéreas; añadir pruebas independientes con diferentes orígenes y delays.
2. Exportar de manera explícita las capas RSD procesadas, conservando una opción inequívoca de datos originales y verificando NoData y relectura.
3. Diseñar la extensión de filtros 2D y deconvolución a radar aéreo con pruebas de límites, delay, cancelación y comparación externa verificable.
4. Ampliar la auditoría de SEG-Y con retardos variables por operación y datos de más adquisiciones; mantener bloqueadas las combinaciones no validadas.
5. Construir una matriz por filtro y modalidad que vincule implementación, tests sintéticos, pruebas reales y referencia independiente, sin confundir disponibilidad con validación científica.
