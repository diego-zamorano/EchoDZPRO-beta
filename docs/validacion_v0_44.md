# EchoDZPRO v0.44 — trabajos en segundo plano

La ventana principal solicita cancelación si se intenta cerrar durante una operación modal. Mantiene la sesión abierta hasta que el usuario vuelva a cerrarla. Un guardado que ya reemplazó el archivo se informa como completado.

En Qt nativo de Windows pasaron 60 pruebas de test_close_job_044.py y test_projects.py. Los 15 casos de interfaz usan hilos reales con operaciones simuladas de importación, exportación, unión, detección de fondo y guardado. Se comprobó progreso al 40 %, cierre, cancelación y error, ausencia de hilo activo al regresar y conservación de la sesión. La prueba de guardado cancela antes de escribir y compara el destino anterior byte a byte.

La ejecución aislada denegó la creación de un enlace físico temporal. La repetición nativa tuvo permisos suficientes. Estas pruebas no simulan la terminación forzada de Windows.
