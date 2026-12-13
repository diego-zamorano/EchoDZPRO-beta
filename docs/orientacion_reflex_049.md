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
