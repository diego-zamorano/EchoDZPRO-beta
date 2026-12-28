# v0.60.24 — Escenas 3D que se pueden reabrir

La exportación de escenas ZIP comprueba los límites que utiliza el lector antes de reemplazar el destino: 512 MiB por archivo, 32 MiB por parte VTP sin comprimir, 256 MiB de arreglos VTK expandidos en total y 2 MiB de manifiesto. Se limita asimismo el tamaño de metadatos. Un error o cancelación antes de la sustitución conserva el archivo anterior. El ZIP incluye también las capas ocultas; si supera los límites hay que reducir los datos cargados. Las exportaciones VTP individuales mantienen sus propios límites.

La regresión aprobó 23 pruebas de exportación, importación y VTP, incluidas pruebas de límites artificialmente reducidos y conservación del destino. Otra ejecución aprobó 30 pruebas de integración, entre ellas la exportación y reapertura de una escena con RSD real, picking de fondo y capa procesada, con verificación del hash del RSD. Tras ajustar los mensajes, 17 pruebas seleccionadas de exportación, importación y diagnóstico aprobaron. Los límites controlan recursos, no validan la interpretación científica.

El visor sigue siendo experimental. La causa de la captura negra del viewport no está establecida y siguen pendientes la aceptación visual directa, la validación geológica de superficies y las pruebas en otro equipo.

El ejecutable Windows compilado abrió y cerró una escena sintética, aprobó el diagnóstico del framebuffer 3D y la verificación general automatizada en este equipo. La nueva ruta de rechazo por límites no se ejercitó interactivamente en el ejecutable. No se repitió la batería 3D completa de 250 pruebas de la 0.60.22 para este cambio acotado.
