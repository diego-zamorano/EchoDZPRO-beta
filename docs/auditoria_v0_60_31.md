# v0.60.31 — Indicador del perfil activo 2D en el visor 3D

El visor 3D conectado recibe los cambios de perfil activo de la sesión 2D. Resalta la trayectoria correspondiente en la leyenda y con un trazo más grueso, sin modificar la visibilidad de las capas, la cámara ni los datos. Si el perfil activo no forma parte de la instantánea 3D o su identidad, proyecto o CRS ya no coinciden, el visor lo indica y no atribuye la selección a otro perfil. El cursor 2D conserva su protocolo independiente.

La escena sigue siendo una instantánea: cambios en capas, pickings, archivos, procesamiento, coordenadas o datum no se incorporan automáticamente; hay que volver a abrir el visor. La sincronización del indicador no valida ni actualiza la geometría 3D. La aplicación permanece experimental.
