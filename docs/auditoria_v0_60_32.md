# v0.60.32 — Sincronización de perfil 2D/3D

El visor conectado indica en tiempo real qué perfil 2D está activo mediante la leyenda y el grosor de su trayectoria, sin cambiar la cámara ni la visibilidad. Si el perfil no pertenece a la instantánea o cambió su identidad o CRS, se señala que no está en la escena. Al abrir una escena independiente u otro controlador que no admita sincronización, la actualización 2D continúa sin exigirla.

Una primera ejecución de regresión detectó que un controlador simulado usado por las pruebas de archivo no tenía el nuevo método; se corrigió la llamada y se repitieron esas pruebas junto con la sincronización entre procesos. Una tentativa de empaquetado intermedia se rechazó por detectar diferencias entre el código compilado y el código fuente durante esa corrección; no constituye una entrega. El visor sigue usando una instantánea: filtros, pickings y datos cambiados requieren reconstruir la escena.
