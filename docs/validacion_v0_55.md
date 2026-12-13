# v0.55 — adquisición aérea AD1 y AD2

La extensión doble identifica el canal sin atribuirle una función física. El registro conserva un índice original desde uno y muestras Float32 little-endian por traza. Para los segmentos identificados por el patrón de vuelo de San Quintín del 20 de mayo de 2019 se usa el informe de campaña, 8192 muestras y 400 MHz. El eje instrumental va de 0 a 20477,5 ns. La geometría no procede de una cabecera. Settings > Advanced import permite cambiarla. En otros vuelos se confirma en una sola ventana. Un tamaño divisible no demuestra por sí mismo la geometría.

El lector rechaza valores no finitos y registros truncados. Los archivos a partir de 32 MiB se importan mediante almacenamiento temporal de solo lectura tras la decodificación. Se verifican memoria y espacio libre, se comprueba la huella durante la lectura y se permite cancelar. El proyecto conserva la geometría y la identidad de cada canal y verifica su contenido al reabrir.

Se usa la escala de grises invertida con cero en gris medio. Los valores se mantienen como amplitudes nativas, sin calibrar voltaje. No se asignan posiciones por tamaño, nombre, orden de selección ni semejanza entre canales. Los BIN se muestran sin mapa base y con tiempo instrumental. Navegación y referencia vertical se tratarán en v0.57. Procesamiento, picking y exportación aéreos corresponden a v0.58.

## Datos de referencia

El conjunto local contiene 18 BIN y 16 contenidos únicos, entre 154 y 3189 trazas. Se hizo relectura independiente por bloques comparando todas las muestras con NumPy y SHA-256 inicial y final. Hay ocho contenidos con CSV coincidente por nombre, canal y cantidad de filas. Esta coincidencia no demuestra la asociación física. El inventario local y los originales se excluyen de la distribución.

Las pruebas sintéticas cubren caché, lectura directa, cancelación, presupuesto insuficiente, valores no finitos, rechazo de CSV automático, extremos del eje, intercambio de canal en Qt y guardado y reapertura.

## Verificación Windows x64

Python 3.13.5 y Qt nativo. La suite completa pasó 1001 pruebas en 266,38 s sin fallos ni omisiones. PyInstaller 6.12.0. El ZIP se releyó y se extrajo en una ubicación independiente. El ejecutable preservó el SHA-256 de cada canal de 3187 trazas tanto en el archivo como al reconstruir los bytes desde su matriz. Pasaron las pruebas de arranque, la demostración sintética, la comprobación de GPR terrestre y los informes de lectura para Dickson y tres RSD. Sin prueba en otro equipo para esta versión.

El radar aéreo ReflexW de Cipreses, con cabeceras distintas y retardos por traza, se mantiene separado de estos BIN. Su soporte corresponde a v0.56.
