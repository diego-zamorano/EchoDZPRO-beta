# v0.60.72 — texturas sísmicas 3D experimentales

Las cortinas sísmicas utilizan una textura de amplitudes visuales con resolución separada de la malla, limitada por un presupuesto de píxeles y transferencia de la escena. Se conservan los huecos de navegación y las máscaras; no se modifican las muestras de adquisición. La textura es una representación de visualización con cuantización a 16 bits y no sustituye los datos científicos. Se informa cuando el presupuesto impide utilizarla o cuando valores extremos se saturan en pantalla.

El recorte de una cortina conserva su textura. Los archivos de escena 3D incluyen la imagen, sus coordenadas y transparencia con límites y verificación de integridad; el lector admite escenas anteriores sin textura. La exportación de una capa individual a VTP advierte que no contiene la imagen de textura y requiere confirmación. Los cambios de filtros o de visualización actualizan las cortinas sin reemplazar la escena, siempre que no hayan cambiado las referencias, geometría u otras condiciones que requieren reconstrucción.

## Estado y límites

En pruebas con los cuatro perfiles Dickson se prepararon ocho texturas, correspondientes a las capas originales y procesadas, sin modificar los archivos originales. Las capturas comparativas muestran más detalle que la malla anterior; la vista completa a exageración 1× sigue siendo clara, de modo que no se afirma paridad visual con la vista 2D ni con SonarDZPRO. Las texturas nuevas se aplican a cortinas sísmicas; no se declara equivalencia para radar o RSD.

En Windows, las pruebas dirigidas de texturas, perfiles reales y sincronización aprobaron 16 casos. Las pruebas de exportación, actualización y texturas aprobaron 17 casos y omitieron uno por no configurar los cuatro perfiles en esa ejecución; se ejecutaron aparte con los cuatro perfiles. La regresión 2D seleccionada aprobó 187 casos. Las capturas reales se inspeccionaron en el framebuffer VTK; no equivalen a una comprobación de toda la presentación de escritorio ni a una auditoría científica completa.

El fallo intermitente de creación de contexto OpenGL al repetir ciertas secuencias de exportación VTK en un hilo secundario sigue abierto. Las comparaciones, hipótesis descartadas y el diseño de una posible solución están descritos en `diagnostico_contextos_opengl_06071.md`. La versión es experimental y no ha superado la auditoría completa de estabilidad 3D.
