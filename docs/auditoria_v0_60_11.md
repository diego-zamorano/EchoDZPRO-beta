# v0.60.11 — Waypoints del proyecto en el visor 3D

Las anotaciones de waypoint se muestran como puntos con su nombre y color en capas 3D. En navegación se usa la coordenada de la traza correspondiente en el plano relativo; no se asigna una elevación ni una posición de reflector. Los pings con GPS ausente, CRS incompatible o proyección no válida se omiten sin desplazarlos a otro punto. Cuando está visible el plano SideVu de la misma adquisición, sus marcadores comparten ese plano aproximado. Los marcadores de fondo existentes conservan la estimación SideVu de lecho plano y se identifican como no levantados topográficamente.

La visibilidad y opacidad de punto y etiqueta se sincronizan. Las instantáneas exportadas conservan el nombre y las capas restauradas vuelven a dibujarlo. La lista se limita a 2.000 marcadores; los omitidos se informan. Las anotaciones de pincel no se proyectan. Cualquier edición en 2D requiere volver a abrir el visor para actualizar la instantánea.

El visor 3D permanece experimental. No se ha validado una superficie con varios horizontes reales independientes ni establecido una referencia física del radar aéreo.

Validación: 183 pruebas 3D aprobadas con VTK y datos reales, incluyendo SideVu pareado, ubicación GPS, estimación de fondo y conservación de etiquetas en instantáneas. La regresión 2D seleccionada registró 93 aprobadas y una omisión por ZIP histórico no configurado. El ejecutable empaquetado construyó una escena sintética con waypoint y pasó la verificación portátil en este equipo. No se ha probado la interacción de los marcadores en otro PC. Pyqtgraph emitió una advertencia de desconexión de señal al finalizar las pruebas.
