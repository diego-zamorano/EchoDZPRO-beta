# Validación v1.07.1

Resultado del usuario en Windows con v1.07: 244 passed, 32 failed, 5 skipped, 12 errors. Los mensajes parciales muestran numerosos SourceChanged. No se ha recibido el log completo.

Linux Python 3.13.5: ejecución real de pytest -q, con ECHODZPRO_TEST_RSD, ECHODZPRO_TEST_TXT y ECHODZPRO_MATLAB_REFERENCE configurados. 273 passed, 2 módulos Qt omitidos, 29.04 s. Cuatro casos nuevos de núcleo: lectura ordinaria y mmap con metadatos simulados distintos, cambios de descriptor y cambios de igual tamaño. Simulación de metadatos no equivale a prueba Windows. Se conserva la detección por ruta y por descriptor; no es una garantía contra escrituras hostiles concurrentes.

Qt: no ejecutado por falta de PySide6. 19 casos previstos, incluyendo cancelación/confirmación de cierre. El fixture usa before_close_func de pytest-qt para evitar diálogo durante limpieza; la confirmación de usuario no cambia. Empaquetado Windows no ejecutado. Se requiere nueva validación Windows y revisión de errores restantes. Rediseño visual pendiente.

Run_Tests.bat escribe Validation_Log.txt y lo muestra al finalizar. Los datos reales no se distribuyen.
