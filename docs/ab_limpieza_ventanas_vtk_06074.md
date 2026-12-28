# Diagnóstico de destrucción de ventanas VTK

Se comparó la escena compleja sintética descrita en `ab_escena_compleja_vtk_06074.md`, en procesos independientes de Windows con la GPU AMD local. Cada proceso intenta diez creaciones y cierres. El control no modifica la limpieza de pytest; `gc` ejecuta `gc.collect()` y procesa eliminaciones diferidas de Qt; `destroy` solicita además `deleteLater()` para cada `SceneDialog` cerrado, sin retención y sin trabajos pendientes; `destroy_only` hace lo mismo sin forzar GC. El parche es exclusivamente del arnés, después del teardown, y no se incorporó a producción.

| Variante | Ciclos completados por proceso |
| --- | --- |
| Control | 4/10, 3/10, 7/10, 7/10, 10/10 |
| GC y eliminaciones diferidas | 10/10, 3/10 |
| Destrucción explícita y GC | 10/10, 10/10, 6/10, 1/10, 4/10 |
| Destrucción explícita sin GC | 10/10, 1/10, 6/10 |

Las ejecuciones incompletas terminaron con fallo WGL y violación de acceso. En los controles se observaron nueve ventanas superiores Qt al finalizar el teardown; las variantes con GC redujeron ese número a cero, pero también reprodujeron el fallo. La retención observada no es suficiente para explicar el problema. Ninguna variante demuestra una corrección, y diez ciclos aprobados no garantizan estabilidad. Los procesos de esta comparación no son muestras suficientes para cuantificar una tasa de fallo.

La prueba crea visores sucesivos en un mismo proceso. El flujo real en `worker.run()` conserva la ventana oculta al cerrarla mediante `_retain_on_close`, por lo que no representa directamente el uso habitual de cerrar y reabrir la escena. La eliminación experimental excluye expresamente ventanas retenidas y ventanas con trabajos activos; no se validó como estrategia para producción ni se debe aplicar a una escena que deba conservarse.

El plugin, los logs y los estados están en `diagnostics/opengl_complex_ab_06074/echo3d_cleanup_ab.py`, `cleanup_3e2cb95271be48e29de9356456c8af8f/` y `cleanup_repeat_0ea76db03f964e80aa0091a542eee657/`. No se alteraron las fuentes de adquisición ni el código de producción.
