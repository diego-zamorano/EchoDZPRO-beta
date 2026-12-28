# v0.60.8 — Reapertura de instantáneas 3D

El menú View permite abrir un ZIP de escena 3D sin cargar un proyecto, en un proceso separado; también existe un botón en el visor 3D. Se recuperan las mallas de visualización, colores, cámara, visibilidad, opacidad y transformaciones visuales. La exageración vertical se puede ajustar sin alterar las coordenadas nativas de las mallas. Cada capa conserva su referencia y procedencia; el emplazamiento visual no establece un datum físico común.

El archivo se abre como vista independiente de solo lectura: no recupera amplitudes completas, historial, procesamiento ni pickings editables y no modifica el proyecto 2D. La importación valida integridad, hashes, procedencia y límites de datos VTK antes de mostrar las capas; la lectura ocurre en un trabajador cancelable. La lectura interna de VTK no se interrumpe inmediatamente.

Esta versión continúa experimental. Siguen pendientes la validación científica de superficies, una referencia física confirmada del radar aéreo y más ensayos con datos reales y en equipos independientes.

Validación: 172 pruebas 3D aprobadas con VTK y datos reales; las nuevas pruebas cubren lectura de vuelta, cámara, capas ocultas, exageración, imagen en vértices, cancelación, alteración de archivos y límites de expansión. La regresión 2D seleccionada registró 110 aprobadas y una omisión por el ZIP histórico no configurado. El ejecutable empaquetado abrió y cerró una escena exportada en un proceso independiente y superó la verificación portátil en este equipo; no se ha probado en otro PC. Pyqtgraph emitió una advertencia de desconexión de señal al finalizar las pruebas.
