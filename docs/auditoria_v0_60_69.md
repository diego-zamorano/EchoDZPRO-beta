# v0.60.69 — escena mixta y cámara inicial

En una prueba visual del portable v0.60.68 con sísmica, RSD, GPR y radar aéreo reales, el árbol aparecía con todas las capas ocultas. La adición de información contextual emitía una señal interpretada como cambio de visibilidad durante la construcción. La conexión de esa señal se pospone hasta terminar de crear las capas iniciales; después se aplican sus estados y las reglas existentes de separación de referencias.

Cuando las adquisiciones visibles se encuentran muy separadas, la cámara inicial se centra en la geometría visible del perfil activo. Los demás objetos mantienen su visibilidad; el botón Reset camera vuelve a encuadrar la escena visible completa. Este ajuste no cambia coordenadas ni referencias verticales.

La prueba de regresión con datos reales de las cuatro modalidades verificó la visibilidad inicial de la cortina activa, el encuadre, la exclusión de referencias incompatibles, la exportación de escena y los hashes de las fuentes. Junto con las pruebas de cámara, integración de cortinas e interfaz, 28 pruebas aprobaron. Una tanda anterior de visibilidad y mezclas aprobó 12 pruebas. El visor sigue siendo experimental y requiere comprobación visual de esta versión portable y pruebas adicionales de rendimiento y equipos.

Antes del ajuste posterior de cámara al cambiar de capa, la batería 3D completa registró 347 pruebas aprobadas y 49 omitidas por datos o servicios no configurados. Varias de las omitidas se habían ejecutado en tandas separadas con archivos reales según `validacion_portable_06068.md`; las pruebas históricas no se cuentan como ejecuciones de esta versión.


Al cambiar a una capa recién activada situada lejos de la cámara, se encuadra automáticamente cuando quedaría fuera del área de trabajo; al activar capas cercanas se conserva el encuadre. La prueba real alternó las cuatro modalidades y verificó el enfoque y el aislamiento de referencias. Esa prueba y las pruebas relacionadas de cámara, capas e interfaz sumaron 25 aprobaciones.

Con el ajuste de reenfoque incorporado, la batería 3D se ejecutó nuevamente: 347 aprobadas y 49 omitidas por datos o servicios no configurados, con la advertencia de desconexión de señal de pyqtgraph al cierre. La prueba mixta real y las otras 24 pruebas específicas se ejecutaron por separado con los archivos configurados.

La compilación v0.60.69 se comprobó visualmente maximizada con una escena mixta real de 256 trazas por modalidad, sin servicios en línea: la sísmica activa apareció al abrir; activar RSD, GPR y radar aéreo mostró cada capa con su advertencia de referencia y centró su geometría. El menú contextual de capa mostró el control Opacity. La orientación y proporción de algunos perfiles puede presentarlos casi de canto o muy delgados; debe girarse la cámara o ajustarse la exageración para examinarlos. La prueba utiliza sectores y no valida toda la extensión ni un datum común.
