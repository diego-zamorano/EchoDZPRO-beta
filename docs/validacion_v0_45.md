# EchoDZPRO v0.45 — recuperación

Se eligió un intervalo de tres minutos. Cada sesión usa un nombre aleatorio en la carpeta local de recuperación. La copia se reemplaza de forma atómica y se conserva al cerrar. El usuario puede ordenar las copias por fecha en File > Recover Project. Las copias anteriores no se purgan automáticamente. Los archivos .echo contienen rutas y datos del proyecto y requieren las grabaciones originales.

El autoguardado usa un hilo con una instantánea de las entradas, capas, catálogos y anotaciones. Se omite en demostraciones, con diálogos modales activos, sin cambios o si el proyecto no admite guardado. No marca la sesión como guardada. El usuario elige el destino definitivo tras recuperar.

En Qt nativo se ejecutaron test_recover_relocate_and_rollback y test_offline_recovery junto con ocho pruebas de inventario. Se usaron dos fuentes RSD sintéticas, un fallo simulado de sincronización de disco, una ruta movida, cancelación, sustitución incorrecta y recuperación con la fuente verificada. El archivo anterior se conservó byte por byte. Se simuló un error DNS de una tesela y se rechazó un manifiesto corrupto sin cambiar el proyecto. Se invocó la rutina de autoguardado directamente. No se llenó el disco físico ni se interrumpió la alimentación del equipo.

La regresión windows-045.log terminó con 850 aprobadas y un fallo del contrato del menú File. Tras añadir Recover Project a la lista esperada, test_workspace_layout_and_menu pasó por separado. El arranque nativo con --smoke-gui devolvió GUI smoke OK.

El desarrollo se detiene por solicitud del usuario en v0.45. El siguiente hito pendiente es v0.46, auditoría GUI completa.
