# Auditoría de la candidata 2D v0.49 en desarrollo

La distribución de referencia sigue siendo v0.48. La prueba en el segundo equipo consta en validacion_v0_48.md y solo cubre esa beta.

## Evidencia añadida

- C14. Gestión de archivos. test_recording_order_049.py comprueba orden inválido, cancelación, selección, deshacer y rehacer, persistencia e identidad del historial. test_append_recordings.py comprueba eliminación y canal por grabación.
- S09 y S10. test_presets_049.py verifica la transferencia de filtros, la negativa a transferir referencias locales, un límite de frecuencia incompatible y la ausencia de cambios ante error. La comparación visual usa la misma tabla de color y los mismos niveles en ambas imágenes.
- R14. test_exports.py verifica proyección a ambos lados y relectura con celdas sin cobertura. Un GeoTIFF de una banda debe expresar profundidad positiva en metros desde el transductor, con unidad m y etiqueta DEPTH_REFERENCE=TRANSDUCER. Se exige el mismo CRS proyectado métrico del plano. No se deben etiquetar cotas absolutas como profundidades. El modelo calcula el alcance oblicuo por distancia horizontal y profundidad local. Falta comprobarlo con batimetría de campo independiente y evaluar oclusiones.
- R18. View → Compare RSD channels presenta lecturas originales por reloj y alcance acústico. Un desfase distinto de cero indica una observación vecina dentro del intervalo de adquisición del canal. No se establece una tolerancia de simultaneidad. Empates, marcas repetidas, falta de cobertura y datos inválidos se distinguen de amplitud cero. Igual alcance entre haces no implica igual posición geográfica. test_sidevu.py ejercita el cursor y el cambio de perfil. Sigue siendo provisional la interpretación de palabras de SideVu de tres bytes.

## Alcance y límites

El inventario de 101 requisitos contiene 20 implementados, 68 con cobertura parcial, 4 excluidos y 9 de 3D pendientes. S08 conserva su identificador y su hito histórico aunque el usuario descartó Flip. La cobertura parcial señala trabajo existente y no acredita por sí sola el cumplimiento del criterio completo.

Se mantienen los límites de auditoria_v0_47.md sobre SideVu y la dirección de ReflexW. La coincidencia de Smart Picking en un tramo de Dickson no acredita su precisión universal. El inicio de 3D sigue condicionado a la aceptación de 2D.

## Regresión en Windows

Con Qt nativo, referencias locales y datos de prueba habilitados, la primera ejecución terminó con 868 aprobadas y una discrepancia en la lista de requisitos de test_domain.py. Tras comprobar C14 y sincronizar las expectativas de estado, la ejecución sobre 482d20c terminó con 869 aprobadas, cero fallidas y cero omitidas en 189,25 s. Es una prueba del código fuente, no del ejecutable de distribución.
