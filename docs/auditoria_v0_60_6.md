# v0.60.6 — Fuente de fondo para SideVu 3D

Al preparar el visor 3D con SideVu activo, se puede utilizar el fondo registrado por la sonda o elegir un horizonte de Traditional/ClearVu de la misma adquisición. También se puede cargar un `.epick` que corresponda de manera unívoca a un canal vertical cargado. La tolerancia temporal es configurable; el valor inicial es 40 ms. Las correspondencias ambiguas, trazas sin picking y huecos no se rellenan.

Se reutiliza la proyección SideVu del visor 2D. La escena documenta el canal, horizonte, método de correspondencia y tolerancia; cada banda mantiene su interpretación de amplitudes. La representación es una proyección aproximada sobre un plano relativo, no batimetría medida ni un datum vertical. La interpretación legacy de algunos grupos de tres bytes sigue sin validación acústica.

El visor 3D sigue en desarrollo: permanecen pendientes una reapertura nativa de escenas, validación científica de superficies, definición física del radar aéreo y más comprobaciones con datos reales y equipos independientes.

Validación: 161 pruebas 3D aprobadas con VTK y datos reales, incluida la proyección de ambos canales usando un picking del fondo registrado; selección y carga de archivo comprobadas por pruebas de interfaz. Regresión 2D seleccionada: 35 aprobadas y una omitida por ZIP histórico no configurado. El ejecutable incluyó los módulos nuevos, abrió y cerró una escena sintética y pasó la verificación portátil en el equipo de desarrollo. No se probó interactivamente la selección en el ejecutable empaquetado ni en otro equipo. Pyqtgraph emitió una advertencia de desconexión de señal al finalizar las pruebas 3D.
