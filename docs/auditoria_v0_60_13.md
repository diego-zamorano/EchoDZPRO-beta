# v0.60.13 — Posición del cursor 2D en la vista 3D

Mientras la escena 3D de proyecto esté abierta, mover el cursor por el perfil 2D muestra `+ 2D GPS` en la coordenada horizontal de la traza correspondiente. Se usa la navegación exacta de esa traza, independientemente de la reducción visual de la línea; no se extrapola ni se rellena GPS faltante. Si el perfil o su CRS ya no coinciden con la instantánea, o si su capa no está visible, el indicador se oculta.

El indicador se coloca en el plano relativo de visualización o en la altura de plano explícitamente declarada por el usuario. No representa la profundidad de la muestra bajo el cursor, una elevación medida ni un reflector. Es transitorio: no modifica datos, proyectos o escenas exportadas. La comunicación local entre procesos se limita en frecuencia y tamaño; el visor sigue siendo una instantánea para otros cambios.

El visor 3D continúa experimental; quedan pendientes validación científica de superficies con horizontes reales independientes, referencias físicas del radar aéreo, y ensayos en otros equipos.

Validación: 195 pruebas 3D aprobadas con VTK y datos reales, incluyendo comunicación entre procesos, posiciones exactas de RSD y sísmica, GPS ausente y visibilidad; una comprobación adicional verificó el ocultamiento tras cambiar CRS. La regresión 2D seleccionada registró 96 aprobadas y una omisión por ZIP histórico no configurado. El ejecutable empaquetado confirmó el cursor por comunicación local y pasó la verificación portátil en este equipo; no se ha probado en otro PC. Pyqtgraph emitió una advertencia de desconexión de señal al finalizar las pruebas.
