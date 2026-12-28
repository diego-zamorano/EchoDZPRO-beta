# Auditoría v0.60.97

View incorpora File Info con metadatos interpretados por EchoDZPRO, coordenadas, ejes, configuración y filtros; no incluye cabeceras aún no decodificadas. El histograma describe valores originales válidos, mediante muestreo acotado cuando corresponde; no representa la señal filtrada.

Frequency Spectrum incorpora selección de una traza y escala logarítmica de potencia. También admite perfil, ventana o área seleccionada y procesa las capas visibles. Calcula densidad espectral de Welch (Hann, solapamiento 50 %, eliminación de media), no amplitud acústica calibrada; rechaza ventanas con NoData. RSD registra intensidad detectada y no permite reconstruir el espectro de la señal acústica original. Migración activa y operaciones que excedan el presupuesto se rechazan explícitamente.

Trace Wiggle permite seleccionar el número o seguir el cursor sin bloquear la interfaz, usa la señal con las capas visibles y conserva los huecos. Se rechazan migraciones activas y grids radar que exceden el presupuesto. La representación RSD usa la grilla de visualización de distancias.

Validación: pruebas de máscaras, ganancia, interacción, escala logarítmica, FFT y frecuencia conocida; comparación de wiggle con procesamiento FFT del SEG-Y real de Todos los Santos. No se probó en otro equipo.

Regresión de interfaz: 99 aprobadas. Otra ejecución dirigida con el SEG-Y real: 70 aprobadas; las dos ejecuciones comparten pruebas.
