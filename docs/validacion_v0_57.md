# EchoDZPRO v0.57 — validación en curso

## Navegación aérea

La navegación CSV se asocia explícitamente. Contiene Este, Norte, elevación y número de traza desde 1. Se exige una fila finita por traza y se conserva la huella SHA-256 del CSV y una copia de las coordenadas en el proyecto. El usuario debe verificar la correspondencia física de cada fila con la traza. Coincidir en número de filas no demuestra esa correspondencia. Las coordenadas y la elevación no reciben automáticamente un CRS ni una referencia vertical.

## Referencia aérea

La calculadora solicita tiempo cero, velocidad en aire y referencia vertical. Con un tiempo de reflexión superficial explícito puede calcular el tiempo bajo superficie y estimar la elevación de la superficie desde una elevación del avión. Emplea una aproximación vertical con transmisor y receptor coincidentes. No corrige geometría de antenas ni retornos oblicuos. Los parámetros de referencia se guardan en el proyecto y se pueden eliminar; el cálculo no altera muestras ni aplica una corrección espacial a la imagen.

Las pruebas físicas usan ejemplos sintéticos. No hay validación independiente de elevaciones calculadas con una referencia de campo. Los retardos individuales de ReflexW se conservan sin aplicar.

## Fuentes

Conway y colaboradores, radar aerotransportado sobre los glaciares Bering y Malaspina, https://www.cambridge.org/core/journals/annals-of-glaciology/article/lowfrequency-icepenetrating-radar-system-adapted-for-use-from-an-airplane-test-results-from-bering-and-malaspina-glaciers-alaska-usa/D5B00C1FECE626BA5796F8888A709BE9

Regresión acumulada sobre una copia fija en Windows con Python 3.13.5 y Qt nativo: 1037 pruebas aprobadas en 289.74 segundos. El ejecutable de la candidata pasó las pruebas automáticas incluidas y abrió el ejemplo ReflexW sintético.

## Comprobaciones de la candidata

El BIN AD1 DGA_20190520_134704_0001 y su CSV se leyeron con 3188 filas y sus hashes se conservaron. La correspondencia física traza a traza no se ha confirmado de forma independiente. El ejecutable extraído abrió el ejemplo ReflexW sintético y superó las pruebas automáticas incluidas con la demostración. Estas comprobaciones no sustituyen la aceptación de campo ni la regresión acumulada.
