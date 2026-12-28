# v0.60.73 — corrección de posicionamiento de textura 3D

La textura de detalle sísmica de la v0.60.72 interpolaba las coordenadas de textura linealmente dentro de cada triángulo. Esa relación no es válida en general para una conversión de dos velocidades o un eje de tiempo irregular y podía representar un reflector en una posición visual incorrecta.

La v0.60.73 omite la textura de detalle en ambos casos, informa el motivo y conserva la cortina de malla anterior. La textura sigue disponible para el modelo de velocidad única con eje temporal uniforme. Esta restricción es de visualización: no modifica los archivos ni las amplitudes.

Las pruebas dirigidas con VTK de textura, dos velocidades, sincronización y exportación aprobaron 22 casos; dos se omitieron en esa ejecución por no configurar un picking manual y los cuatro perfiles reales. La validación completa de la relación entre tiempo, posición y textura para modelos de dos velocidades sigue pendiente. El fallo intermitente OpenGL descrito en `diagnostico_contextos_opengl_06071.md` también continúa abierto; el visor sigue siendo experimental.
