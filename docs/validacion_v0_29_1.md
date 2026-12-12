# EchoDZPRO v0.29.1 — Auditoría ampliada en Windows

El informe anterior conserva la evidencia del primer candidato. Esta revisión incorpora el formato BIN confirmado, otras dos adquisiciones sísmicas y un tercer RSD. La prueba con el RSD 1452 no reproduce la grabación histórica 1254.

## Control de archivos

El usuario confirmó Float32 little-endian por traza, 7920 muestras, 8000 Hz y CSV Este, Norte, elevación en metros e índice desde 1. El CRS horizontal de Dickson es EPSG:32718. No se asignó datum vertical. Se verificaron las 8287 filas después de reabrir el proyecto sin interpolación ni eliminación de duplicados. El selector solicita una referencia explícita para este formato. Las columnas geográficas con nombres mantienen el flujo anterior. Se rechazan índices desordenados, recuentos inconsistentes, valores no finitos y CRS angulares o en pies.

| Entrada | Muestras por traza | Trazas | Comprobación adicional |
| --- | ---: | ---: | --- |
| TXT | 3920 | 2037 | Lectura y ganancias frente a MATLAB |
| SEG-Y | 7920 | 1701 | IBM, XY y gradiente por distancia |
| BIN | 7920 | 8287 | Matriz Float32 y CSV proyectado |
| ReflexW DAT/PAR | 3920 | 13639 | Lectura independiente de registros con prefijo de 158 bytes |
| ReflexW 01T/01R | 3920 | 669 | Lectura independiente y comparación entre lectores |

Los pares ReflexW no proporcionaron coordenadas XY válidas. Se conservaron sin georreferenciar. En ambos se comparó la matriz completa con una vista NumPy estructurada del archivo y se comprobó el zoom con ganancia y hash original. Se verificaron cancelación durante la lectura y rechazo por presupuesto de 1024 bytes en ambos pares, BIN y SEG-Y.

## Paridad de ganancias

MATLAB R2026a Update 3 ejecutó las funciones originales de SonarDZPRO v3.122. Diferencia absoluta máxima cero en todos los valores comparados, para estos parámetros solamente.

- TXT completo con AGC de 10 ms y límite 3, Energy decay de 6 dB por 100 ms y límite 20 dB, potencia 1 con referencia 10 ms y límite 20 dB, normalización a RMS 1000 con máximo 20.
- SEG-Y completo con gradiente de -3 dB por 100 m. También coincidieron las distancias acumuladas calculadas en metros desde la primera traza.

## Regresión real

Para repetir cada caso, configurar ECHODZPRO_AUDIT_FILE con la ruta de la adquisición y ECHODZPRO_AUDIT_OPTIONS con las opciones JSON de lectura. Ejecutar python -m pytest -q tests/real_profile_audit.py. En el BIN se requieren samples_per_trace, sample_rate_hz, csv_path y crs. El ensayo presupone segmentos válidos en las trazas 3 a 9 y no evalúa la interpretación geológica.

Pasaron ocho casos individuales con Qt offscreen en Windows. Se usaron las cinco entradas sísmicas anteriores y los RSD 1452, 1523 y LV06. Se comprobó reapertura .echo, identidad y amplitudes, zoom, edición manual y Smart, conservación de los huecos de la previsualización, guardado y carga .epick, deshacer y rehacer. Los canales SideVu se comprobaron con picking bloqueado. Cuatro pruebas de lectura adicionales pasaron con el RSD 1452.

## Límites

El DAT con PAR tiene cero en el campo de tamaño de muestra de la cabecera de traza, y se interpreta con su archivo PAR. El 01T sí contiene la firma binaria admitida por Bubbles DAT. Una copia temporal con extensión DAT, sin cambiar un solo byte, se decodificó con el segundo lector a 8000 Hz y coincidieron las 3920 por 669 amplitudes. Esto verifica la compatibilidad binaria de ese perfil. La prueba con un DAT original de Bubbles y su CSV geográfico real sigue pendiente. No usar las 8287 filas del CSV del BIN en otro perfil. Queda pendiente la reproducción exacta con 12MAR24-1254-02.RSD. No se acredita la aceptación global 2D ni 3D.

## Suite final

Windows 11, Python 3.13.5 x64. Con la referencia MATLAB, el TXT real y el RSD 1523 configurados se ejecutaron 699 pruebas en 65,92 s. Todas pasaron, sin omisiones ni advertencias. Pasaron también el arranque con Qt nativo y seis pruebas seleccionadas de interfaz, importación y visor. No se suman las repeticiones al total. La verificación de Qt fue automatizada, sin inspección visual manual.
