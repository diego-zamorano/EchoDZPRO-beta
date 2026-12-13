# Validación de EchoDZPRO v0.43

La vista 2D conserva resultados de trazas completas de filtros independientes en una caché LRU de 32 MiB de amplitudes. Se invalida al cambiar el perfil o la pila de procesamiento. Los filtros espaciales y la migración siguen su flujo de bloques. Exportación y recorte conservan la resolución original.

Se probaron diez vistas consecutivas de 320 trazas y 512 muestras, desplazadas 40 trazas. Con pasabanda Butterworth de 100 a 1200 Hz y orden 4, las muestras de la vista coincidieron con y sin caché. La prueba automatizada cubre solapamiento, repetición de trazas, presupuesto e invalidación al cambiar la pila.

| Archivo o flujo | Mediana sin reutilización | Mediana con reutilización |
|---|---:|---:|
| Dickson TXT, 3920 × 2037, cálculo de vista | 94.4 ms | 12.9 ms |
| Dickson BIN, 7920 × 8287 en SSD, cálculo de vista | 223.5 ms | 33.3 ms |
| Dickson TXT, ventana nativa con captura del pintado | 106.3 ms | 23.2 ms |

Medianas de los nueve desplazamientos posteriores a la primera vista. El primer cálculo del BIN fue 199.7 ms sin caché y 237.1 ms al llenar la caché. El límite cubre los datos de trazas conservados y no toda la memoria de la interfaz. La optimización beneficia vistas que se solapan. Queda pendiente medir saltos amplios y cadenas de filtros espaciales en el hito de procesos en segundo plano.

En Windows pasaron 822 pruebas de regresión, el arranque gráfico y 14 pruebas seleccionadas de Qt nativo. La primera pasada dentro del sandbox falló al publicar un PNG por la restricción de enlaces físicos de Windows. El caso pasó en las dos corridas autorizadas. Registros locales windows-043.log y qt-043.log.
