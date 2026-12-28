# v0.60.9 — Tramos continuos e intersecciones de horizontes 3D

Al interpolar una superficie se debe escoger un tramo continuo de cada horizonte que contenga huecos conocidos. El programa no une automáticamente tramos separados y registra los perfiles, horizontes y tramos seleccionados. Las coincidencias XY exactas con igual altura se consolidan; las alturas incompatibles en el mismo XY se rechazan en vez de promediarlas.

La cota máxima de arista reduce tramos no soportados, pero no identifica todos los huecos ni valida que los horizontes representen un mismo reflector. El resultado es interpolación visual, no una medición; el usuario debe confirmar y documentar la compatibilidad vertical. La versión continúa siendo experimental.

Se comprobó el algoritmo con navegación sísmica real de Dickson y dos líneas de picking sintéticas, una desplazada artificialmente: esta prueba valida geometría, no geología. El archivo manual `Dickson_2018-11-21_18-36-55to18-53-42_merged_cut2_P1.epick` disponible no coincide con la identidad del TXT del mismo nombre; por ello no se usó ni se alteró ninguno de los dos. La validación de una superficie con varios horizontes manuales reales independientes sigue pendiente.

Validación: 176 pruebas 3D aprobadas con VTK y datos reales configurados, incluidas selección de tramos, cruces compatibles e incompatibles y navegación de Dickson con pickings sintéticos. La regresión 2D seleccionada registró 101 aprobadas y una omisión por ZIP histórico no configurado. El ejecutable empaquetado abrió una escena sintética y pasó la verificación portátil en este equipo; la selección de tramos no se probó interactivamente en el ejecutable ni en otro PC. Pyqtgraph emitió una advertencia de desconexión de señal al finalizar las pruebas.
