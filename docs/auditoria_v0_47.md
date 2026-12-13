# Auditoría científica v0.47

La regresión acumulada en Windows con Python 3.13.5 y Qt offscreen pasó 861 casos en 194,32 s sin omisiones. Registro local windows-047.log. La evidencia permite preparar la beta 2D dentro de los límites indicados. La aceptación de la distribución en un equipo limpio sigue pendiente.

Los tres pares BIN y DAT de 2026 reproducen la relación binaria documentada en v0.29.2. Para reproducir los números del DAT hay que leer los bytes del BIN como enteros de 32 bits big-endian y convertirlos a Float32. Solo el perfil 14-25-39 requiere además invertir el orden de las trazas. Los tres casos, de 669, 13639 y 669 trazas por 3920 muestras, se comprobaron completos con ECHODZPRO_REFLEX_DIRECTORY. Los pares de CSV coinciden dentro de 7,1 mm en planta al proyectar a EPSG 32718. Esta relación se usa exclusivamente en la prueba. No certifica amplitudes físicas DAT ni permite asignar automáticamente la dirección del GPS.

El caso independiente de difracción usa dos veces la distancia euclidiana a un punto a 75 m de profundidad. La velocidad ajustada difiere de 1500 m/s en menos de 0,1 m/s. El pasabanda de 100 a 700 Hz con transición de 10 % y muestreo a 8000 Hz conserva el tono de 400 Hz y atenúa los de 40 y 1200 Hz dentro de 0,01 de la ganancia ideal en el intervalo central.

| Caso | Referencia | Resultado comprobado |
|---|---|---|
| Tres Garmin RSD | indexRSD v3.122 | 158 063 registros, once campos iguales tras ajustar el origen de los índices de bytes. Ningún registro desconocido. |
| Traditional, ClearVu y SideVu | planAmp v3.122 | 309 330 445 cuentas de 16 bits. Coinciden las doce huellas SHA-256 de canal y haz, en orden de adquisición. |
| Dickson TXT | dickson.mat | 3920 × 2037 amplitudes, identificadores y AGC (10, 3) iguales a la referencia. |
| Dickson SEG-Y | sgy.mat | 7920 × 1701 amplitudes y coordenadas XY iguales. EPSG 32718 indicado por el usuario. |
| Dickson BIN | Lectura directa Float32 little-endian y CSV | 7920 × 8287 muestras a 8000 Hz. Se verificaron las amplitudes y las cuatro columnas E, N, Z e índice desde 1. |
| Smart Picking | smartTrack288, segmento TXT de Dickson | 301 trazas entre anclas 300, 450 y 600. Tolerancia absoluta 1e-9 en valores y coincidencia exacta de la máscara de inferencia. |

Para repetir la comparación Garmin, situar indexRSD, planAmp y dependencias de la versión congelada en el path de MATLAB. Ejecutar reference_rsd_047 con directorios de origen y salida separados. Registrar antes de la ejecución el SHA-256 hexadecimal de cada archivo en la salida como nombre.RSD.sha256. Definir ECHODZPRO_RSD_DIRECTORY y ECHODZPRO_RSD_REFERENCE y ejecutar test_rsd_reference_047.py. La comparación pasó en 18,74 s. Las seis bandas laterales contienen tres bytes por muestra y solo se contrasta la lectura histórica de los primeros 2N bytes. Sigue sin acreditarse la interpretación física de los grupos de tres bytes.

ECHODZPRO_DICKSON_REFERENCE apunta a reference029 con inputs.sha256 y los MAT. ECHODZPRO_TEST_TXT identifica el TXT y su carpeta. Los archivos de adquisición se verificaron antes y después de la lectura. Pasaron 23 casos de test_dickson_047, test_unified_picking, test_migration_reference, test_multiples y test_quality_039 con las referencias locales habilitadas. Este resultado no resuelve la orientación de ReflexW ni generaliza la precisión de Smart Picking a otros reflectores.
