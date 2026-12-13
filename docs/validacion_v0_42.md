# Validación de EchoDZPRO v0.42

Se retiró del alcance la migración de proyectos y pickings de SonarDZPRO. El diálogo de picking usa .epick. Se conserva la referencia histórica fuera de la distribución. El criterio de aceptación 2D incluye revisar Smart Picking con nuevas anclas.

La caché SSD opcional cubre apertura, incorporación, reapertura y Cut, incluidos recortes filtrados y máscaras SEG-Y extendidas. El presupuesto del importador es configurable. Las muestras originales permanecen referenciadas por los manifiestos. La caché usa archivos temporales privados. El presupuesto estima memoria de trabajo del lector y no equivale a un tope de memoria del proceso.

Validación en Windows con 821 pruebas superadas, arranque gráfico correcto y 12 pruebas seleccionadas de Qt nativo. La interfaz nativa abrió el TXT de Dickson, guardó y reabrió el proyecto con caché activa y huellas idénticas. Los cuatro canales RSD dieron huellas iguales en SSD y RAM. Pasaron las pruebas de halos, fondo global y Cut por bloques. Registros locales windows-042.log y qt-042.log.

Dos importaciones por modo del RSD de 587 MB de muestras y máscaras dieron un pico residente de 756.6 a 756.9 MiB en RAM y 246.6 a 247.0 MiB en SSD. Se alternó el orden, con la caché de Windows sin controlar. Tiempos observados de 14.41 a 18.93 s y 11.05 a 13.82 s, respectivamente.

Línea base para el hito de rendimiento. En Dickson (3920 × 2037), diez vistas de 320 trazas y 512 muestras tuvieron medianas de 2.2 ms en RAM y 3.3 ms en SSD sin filtro, y 103.4 y 101.3 ms con pasabanda Butterworth. Se midió el cálculo de la vista, sin el tiempo de pintado de Qt. El soporte de caché en otras operaciones y la capacidad con grabaciones mayores que la RAM física requieren validación adicional.
