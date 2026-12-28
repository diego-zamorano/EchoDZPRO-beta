# v0.60.4 — Visor 3D experimental: RSD procesado

El visor admite cortinas Traditional y ClearVu originales y procesadas. Para la capa procesada se decodifican las intensidades de visualización y se aplican las operaciones visibles sobre trazas nativas completas, mediante el mismo cálculo del visor 2D, antes de construir la malla reducida. Se mantienen máscaras, huecos y geometría por ping. La interpretación de grupos de tres bytes sigue siendo legacy y no está validada acústicamente; el eje es alcance acústico relativo y no profundidad verificada.

La capa procesada y la original se mantienen separadas y son mutuamente excluyentes al seleccionar cortinas en el mismo marco aislado; el horizonte del fondo puede permanecer visible. El procesamiento se realiza en bloques y conserva las protecciones de presupuesto y cancelación. Los originales permanecen inmutables.

La versión sigue siendo experimental. El visor 3D completo, la alineación física del radar aéreo, la exportación de escenas, la selección de picking para SideVu y la validación científica de superficies siguen pendientes. No se ha realizado aceptación en otro equipo Windows.

Validación: 153 pruebas 3D con datos reales y VTK, y 24 pruebas adicionales de integración de cortinas, radar y GPR aprobadas. La regresión 2D seleccionada registró 74 aprobadas y una omisión por no configurar el ZIP histórico. El programa empaquetado superó la verificación portátil y el arranque y cierre de una escena 3D sintética en el equipo de desarrollo. Pyqtgraph emitió una advertencia de desconexión de señal al finalizar la batería 3D; no se ejecutó la batería 2D completa en este ciclo.
