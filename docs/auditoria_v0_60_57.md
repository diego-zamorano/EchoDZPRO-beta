# EchoDZPRO 0.60.57 — primera interacción de capas 3D

La escena relativa inicia con el mismo aviso de referencia que se usa al
cambiar visibilidad. Los detalles sobre cortinas y actualización de escena
quedan en la ayuda del aviso. Con ello se evita en este caso que el aviso pase
de dos líneas a una y redimensione el lienzo VTK en la primera interacción.

En una comparación instrumentada en Windows con 250 trayectorias sintéticas,
1280 × 800 y una capa ocultada inmediatamente después de abrir la escena,
la v0.60.56 tardó 13,07 ms en el cambio síncrono y 283,17 ms en los eventos
posteriores; el lienzo cambió de 913 × 524 a 913 × 540. Con el ajuste tardó
12,21 ms y 11,72 ms respectivamente, y el lienzo permaneció en 913 × 540.
Es un caso de ensayo en un equipo: no mide latencia física de ratón, no
garantiza rendimiento en otras escenas y otros avisos todavía pueden
redimensionar el lienzo. La prueba de regresión verifica tamaño y visibilidad,
no impone un umbral de tiempo dependiente del equipo.

La regresión seleccionada de sincronización, capas, referencias, medición,
cortinas y cámara aprobó 30 pruebas. Las advertencias científicas sobre datum,
profundidad y origen de datos siguen vigentes; el visor es experimental.
