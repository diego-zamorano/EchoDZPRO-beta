# EchoDZPRO 0.60.54 — cruces de perfiles en superficies 3D

El cálculo de superficies divide cruces entre segmentos de perfiles en XY
cuando sus alturas interpoladas coinciden dentro de 1e-9 m; añade un vértice
común interpolado, no una medición. Si las alturas discrepan o hay segmentos
colineales superpuestos, rechaza la operación sin crear una capa. El análisis
tiene límites de comparaciones y memoria y admite cancelación. La tolerancia
es numérica y deliberadamente estricta, no una tolerancia geológica.

La regresión seleccionada de superficies, interfaz, secciones y radar aprobó
55 pruebas; una prueba adicional con dos archivos RSD reales aprobó y verificó
los hashes originales. Esa prueba utilizó alturas ficticias y no valida datum
ni batimetría. La triangulación no garantiza que toda cara esté respaldada por
mediciones; el usuario debe revisar la geometría y las referencias.
