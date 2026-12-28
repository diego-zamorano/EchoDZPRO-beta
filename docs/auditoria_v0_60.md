# v0.60.0 — Prototipo experimental de navegación 3D

La solicitud del usuario de iniciar 3D habilita este primer incremento; no
constituye aceptación científica de la candidata 2D. Se mantiene la entrega
2D v0.59.62 independiente.

El visor usa VTK 9.5.2 en un proceso separado. Se dibuja una trayectoria por
adquisición, con un máximo global de 50.000 puntos de visualización y un
presupuesto estimado de trabajo de 256 MiB. La preparación es cancelable.
Los huecos de navegación separan los segmentos; no se modifican datos originales.
El sistema de referencia horizontal se toma de la configuración existente.
La proyección local es azimutal equidistante. Los XY métricos sin CRS solo se
comparan dentro del archivo activo. Z=0 es un plano relativo y no un datum,
una superficie de agua, una elevación ni una profundidad.

Todavía no se representan cortinas sísmicas o radar, muestras acústicas,
SideVu en planta, DEM, imagen satelital, picking ni superficies. La escena es
una instantánea: debe cerrarse y abrirse nuevamente para actualizarla. La
cámara VTK de órbita no se considera equivalente validada a SonarDZPRO.

Pruebas: 1508 aprobadas y 81 omitidas en la regresión 2D/3D en Windows;
13 pruebas separadas aprobadas con VTK nativo y RSD real, incluidas cierre y
fallo del proceso 3D sin cerrar la ventana 2D. El RSD se verificó con hash
antes y después. El ejecutable portable superó el arranque 2D, lectura sintética,
renderizado 3D aislado y cierre limpio con variables de entorno de Python y Qt
despejadas. No se ha probado esta versión en otro equipo limpio ni aceptado
como 2D/3D estable.
