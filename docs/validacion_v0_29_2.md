# EchoDZPRO v0.29.2 — Auditoría DAT y GPS

## Procedencia confirmada por el operador

1. Bubbles captura BP en segmentos TXT de hasta 20 MB. Conservar cada segmento y su orden. El TXT combinado o recortado es un derivado.
2. Bubbles une los segmentos y exporta BIN Float32 y CSV de coordenadas. Este par es la referencia anterior a la importación en ReflexW.
3. ReflexW importa el BIN y crea su propio registro de entrada. En las carpetas inspeccionadas los pares son DAT/PAR. El operador escribió DAR/PAR y no se observó ningún DAR. Que un archivo sea compatible con el lector legado denominado Bubbles DAT no cambia su procedencia.
4. ReflexW genera pares procesados como 01T/01R al filtrar. SEG-Y puede exportarse desde ese resultado. Para comparar amplitudes se requiere conocer el perfil padre, la selección de trazas, su sentido y los filtros aplicados.

En el perfil de las 14:25:39 el DAT y el 01T tienen 669 trazas por 3920 muestras. Difieren las 2622480 amplitudes. La diferencia entre etapas es compatible con procesamiento y no identifica por sí sola el filtro aplicado.

## Datos y método

Se inspeccionaron 27 archivos, 2.302.387.933 bytes. Ocho DAT no vacíos con sus PAR coinciden muestra a muestra con una lectura independiente de bloques de 158 bytes de cabecera y amplitudes Float32 little-endian. Se rechazó el DAT vacío de las 14:22:27. P1 y P2 requirieron ampliar el presupuesto a 3 GiB únicamente para esta auditoría. No se elevó el límite predeterminado de 1 GiB.

El DAT de ReflexW de las 14:25:39 también satisface la firma del lector legado readBubblesDAT230. Se ensayó la lectura normal con PAR y una copia temporal idéntica sin PAR con el lector Bubbles. Se usaron 8000 Hz según el intervalo de 0,125 ms del PAR. MATLAB R2026a ejecutó readBubblesDAT230 de SonarDZPRO con las columnas geográficas proporcionadas como opciones. Coincidieron las 3920 por 669 amplitudes y las coordenadas suministradas. Esto comprueba el lector, no el significado físico de las amplitudes ni el sentido de navegación.

## Integridad espacial y de amplitudes

Los tres pares de CSV geográfico y UTM coinciden en elevaciones e índices. Diferencia horizontal máxima de 0,0071 m al convertir de WGS84 geográfico a EPSG:32718. No se infiere datum vertical. El nuevo lector acepta el sufijo _LatLon.csv sin encabezado, en orden latitud, longitud, elevación en metros e índice desde 1. El diálogo DAT permite cancelar o prescindir de esas coordenadas.

La pareja de 2018 de las 23:43:18 coincide directamente en 7920 por 8287 valores. En los tres pares de 2026 se reproduce el DAT al interpretar los bytes de cada Float32 del BIN como entero con signo big-endian y convertir el número resultante a Float32. El par de las 14:25:39 exige además invertir el orden de las trazas, nunca las muestras dentro de la traza. Esta relación se comprobó en todos los valores. No se aplica como conversión en el software. La conversión puede perder precisión. El BIN de Bubbles es la referencia de entrada. La discrepancia aparece entre BIN y DAT, antes de los filtros de ReflexW. Es compatible con una interpretación incorrecta del tipo de dato y del orden de bytes al importar. No se ha verificado la configuración usada. Contrastar con TXT de la misma captura antes de certificar la escala física.

Las trazas 2 a 669 del BIN corto coinciden byte a byte con las trazas 11168 a 11835 del BIN de las 14:31:04, cada una con una sola correspondencia por SHA-256. Las 669 posiciones y elevaciones coinciden con las filas 11167 a 11835 del perfil largo. La traza 1 del BIN corto es constante y no se reconoce por amplitud en el largo. Para el DAT corto, la asociación propuesta es fila CSV = 670 menos índice DAT. Se verificaron 668 trazas DAT contra el DAT largo. La última posición queda inferida por continuidad. Revisar los extremos antes de usar los datos como referencia de terreno. El orden físico absoluto requiere confirmación independiente.

## Pruebas

Windows 11, Python 3.13.5 x64. 703 casos aprobados en 68,58 s sin fallos, omisiones ni advertencias. Arranque nativo correcto y nueve casos seleccionados aprobados con Qt nativo. Tres ensayos adicionales de perfil real con los DAT de 2026 no vacíos pasaron con Qt offscreen. Comprueban persistencia por fila, edición y conservación de muestras. El CSV derivado en orden DAT se verificó por separado al guardar y reabrir el proyecto. Los datos privados y sus derivados se conservan fuera del ZIP.
