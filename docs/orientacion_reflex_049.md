# Orientación relativa de las exportaciones de Dickson

Verificación posterior a RC1, sin cambiar los lectores ni la distribución. Los números de traza de esta tabla empiezan en 1. El perfil de referencia es el BIN de las 14:31:04, con 13 639 trazas de 3920 muestras.

| Exportación corta | Intervalo del perfil largo según ambos CSV | Coincidencias completas de BIN | Orden de DAT respecto al BIN corto |
|---|---|---|---|
| 14:25:39 | 11 167 a 11 835 | 668 de 669 | Inverso |
| 14:43:52 | 12 505 a 13 173 | 668 de 669 | Directo |

Se buscó la huella SHA-256 de cada traza corta entre todas las del BIN largo sin usar GPS. Las trazas 2 a 669 tienen una única coincidencia cada una, consecutiva y en sentido creciente. También se compararon sus bits directamente. En ambos casos la primera traza es constante, difiere de la traza constante correspondiente del perfil largo y carece de coincidencia exacta. Se conserva íntegra.

Las 669 filas de posición y elevación de cada CSV coinciden en orden directo y en un único intervalo del perfil largo, tanto para LatLon como para UTM. En orden inverso solo coincide la fila central. Los índices de archivo no se usaron para localizar los intervalos.

El contraste de DAT con BIN usa la relación de representación documentada en test_reflex_relation. No implica equivalencia de amplitud física. El CSV de las 14:25:39 sigue el sentido del BIN respecto de la exportación larga. Asociarlo directamente por fila al DAT invertiría la relación observada. En RC1 elegir No al consultar el sentido para abrir ese DAT sin dicho CSV. No se ha determinado la causa de la inversión, ni se ha verificado la posición absoluta contra un registro de campo independiente.

Ejecutar pytest tests/test_dickson_047.py -k reflex con ECHODZPRO_REFLEX_DIRECTORY apuntando a BP otro. Cinco casos pasaron en 5,60 s con comprobación de huellas de entrada.

## Corrección posterior a RC1

En la versión de desarrollo, al asociar un archivo *_LatLon.csv con un DAT/PAR o un perfil procesado ReflexW, el cuadro Check trace direction permite las siguientes opciones.

- Open without this CSV conserva la navegación nativa disponible y evita elegir otra tabla automáticamente.
- First CSV row matches first trace utiliza las filas en orden directo.
- First CSV row matches last trace (reverse GPS only) invierte conjuntamente longitud, latitud y elevación después de validar los índices originales del CSV. Solo está disponible para tablas sin reloj de adquisición. Si la tabla incluye UTC, la operación se rechaza en el lector.

En el ejemplo de las 14:25:39, el análisis de solapamiento respalda la tercera opción para el DAT y su propio CSV LatLon. En el de las 14:43:52 respalda la segunda. No se elige el sentido por el nombre o la longitud. Los proyectos conservan las coordenadas ya asociadas y la constancia del orden inverso en la referencia de origen. La reapertura no necesita el CSV ni repite la inversión. Las amplitudes, el orden de trazas y sus identificadores permanecen intactos. La distribución RC1 ya publicada mantiene su comportamiento original.

Las pruebas test_reflex_gps_049.py cubren los dos tipos de perfil, cancelación, asociación directa e inversa, omisión, rechazo de tablas con tiempo, reapertura sin la tabla y cotejo de las 669 posiciones contra la exportación larga.
