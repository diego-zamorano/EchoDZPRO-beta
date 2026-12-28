# v0.60.42 — Superficies GPR relativas

Los horizontes GPR con tiempo cero explícito pueden seleccionarse para interpolar una superficie a partir de al menos dos perfiles distintos. La capa se mantiene en el grupo de radar y queda aislada del terreno y otras referencias hasta documentar una colocación vertical común. Se conservan en la procedencia la velocidad, el tiempo cero y la separación de antenas de cada origen. Los horizontes con tiempo cero desconocido no se aceptan como superficie física; la herramienta tampoco mezcla modalidades distintas. La interpolación no confirma que los horizontes correspondan a la misma estructura ni convierte datums.

Antes del cambio se ejecutaron 21 pruebas con dos omisiones por datos reales no configurados. Después pasaron 25 pruebas con un GPR y un RSD reales configurados: se comprobó la creación de la superficie, su aislamiento, la extracción de sección y el rechazo de tiempo cero desconocido. En la comprobación de GPR se usó el picking manual real, pero la segunda línea fue un desplazamiento sintético y el tiempo cero se proporcionó como hipótesis de prueba; no se validó geológicamente una superficie entre dos perfiles reales. Los hashes de los archivos de adquisición y picking se conservaron.

La profundidad de fondo registrada por el RSD sigue sin convertirse automáticamente en elevación: los archivos disponibles no establecen por sí solos el calado y el datum requeridos. La prueba de superficie GPR no resuelve esa limitación.

Una regresión adicional de superficies, selección, actualización, cámara y selector 2D registró 30 aprobaciones con RSD y sísmica reales configurados. Pyqtgraph emitió una advertencia de desconexión al cerrar.

El portable pasó la verificación Windows, el diagnóstico de framebuffer sintético y la prueba de comunicación del proceso 3D. La creación y sección de la superficie GPR se probaron con Qt/VTK desde el código fuente, no manualmente en el ejecutable ni en otro equipo; el diagnóstico no verifica la presentación del compositor de escritorio.
