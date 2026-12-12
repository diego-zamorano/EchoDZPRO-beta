# Contrato del modelo científico — v1.02

## Identidad y representación

`Profile` representa una fuente y un stream original (canal o perfil de adquisición, identificado explícitamente por el futuro lector). La matriz tiene forma `(n_samples, n_traces)` en todas las modalidades. La orientación visual SideVu ascendente se resolverá en el visor, sin transponer ni modificar la identidad de los registros. Traditional, ClearVu y Seismics conservarán orientación longitudinal horizontal.

`SourceIdentity` = SHA-256 del archivo de amplitudes + identificador textual de stream. `from_file` calcula el hash del contenido por streaming y no depende del nombre o la ruta. Una copia idéntica con el mismo stream tiene igual identidad; cambios de contenido o stream producen una identidad distinta. `TraceKey` = `SourceIdentity` + entero no negativo (int64) del registro original. El lector deberá proporcionar este ID de manera determinista; nunca se usa el índice visual como sustituto. Archivos auxiliares (p. ej., CSV de posicionamiento) requieren metadatos/procedencia adicionales en los lectores y proyectos posteriores. No se supone que el hash autentique la validez científica.

`key_at` y `position_of` mapean entre clave original y posición actual (base cero). Claves de otros streams/fuentes o trazas ausentes retornan `None` al buscar la posición. `take_traces` conserva los IDs, amplitudes, máscara, ejes por traza y coordenadas al seleccionar o reordenar. No es una implementación de Cut, Merge ni Flip de producción; Merge multi-fuente y persistencia quedan pendientes. No se interpolan claves fraccionarias de anotaciones.

## Amplitudes y NoData

Las amplitudes son reales (enteros con/sin signo o floats), sin conversión de dtype ni endian. No se normaliza, interpola, rellena ni filtra. Se copian a `bytes` inmutables y se exponen vistas NumPy de solo lectura; modificar la entrada después de construir el modelo o cambiar la forma de una vista no modifica la fuente almacenada. La máscara booleana indica validez por muestra: por defecto `isfinite`; si se proporciona una máscara, los valores no finitos no pueden ser válidos. NaN, infinitos y centinelas declarados conservan sus bytes originales. Cero y valores enteros finitos son válidos por defecto; no se adivinan centinelas. El consumidor debe respetar la máscara; no leer valores inválidos como ecos reales. `amplitude_unit` es explícita (por ejemplo `counts` o `unknown`).

## Ejes y coordenadas

`Axis` conserva el tipo semántico, unidad, vector y referencia opcional. Los ejes de muestra pueden representar TWT, tiempo unidireccional, profundidad, distancia, rango oblicuo o índice de muestra; los ejes por traza pueden representar tiempo de adquisición, distancia y profundidad. No se genera un eje físico a partir de índices. Los valores conocidos de un eje de muestra deben ser estrictamente monótonos (crecientes o decrecientes); las coordenadas por traza no requieren monotonía. NaN conserva huecos y el infinito se rechaza en coordenadas. Se preservan enteros de alta precisión. Unidades de tiempo: s/ms/us/ns; longitud: m/km/ft; índice: 1. No se convierte TWT a profundidad sin un modelo de velocidad posterior.

`NativeCoordinates` conserva X/Y, Z opcional, unidades y CRS/datum vertical declarados opcionales. No asigna EPSG ni WGS84 por observar valores aparentemente geográficos. CRS `None` significa desconocido, no un CRS por defecto. `horizontal_valid` exige X e Y finitos. Coordenadas ausentes permanecen ausentes. Las cadenas de CRS son metadatos declarados, no se certifica su validez ni se reproyecta en v1.02.

## Límites deliberados

Modelo en memoria; snapshot y máscara requieren memoria adicional, diccionario de posiciones escala con las trazas. No se promete rendimiento de archivos de adquisición grandes. Memmap, caché, presupuestos de RAM y validación de lectores: v1.03+. Las coordenadas de muestra dependientes de cada traza (geometría no uniforme) no se representan con un eje 1D inventado; el lector deberá aportar geometría adicional en una fase posterior. Multiple Picking y proyectos utilizarán estas claves en los hitos correspondientes; no se implementan aquí.

Referencia conceptual: `originalToTrace217.m` y `traceToOriginal217.m` distinguen trazas originales y visuales. `SonarViewerState3122.m` es un puente de estado MATLAB; no se porta como clase monolítica. `scientificRegressionTest375.m` contiene comprobaciones de dominio, incluyendo ámbitos excluidos que no se migran. No se ejecutó MATLAB ni se establece equivalencia numérica con adquisición real.
