# EchoDZPRO 0.60.50 — visibilidad del mapa 3D

Al desactivar la superposición RSD relativa, el mapa ya no se oculta si el
fondo registrado fue desactivado previamente y sigue visible una capa de
navegación compatible. Si fondo y mapa están visibles simultáneamente, el
mapa se oculta al retirar la confirmación, conservando el aislamiento seguro.
El diálogo informa expresamente el desplazamiento gráfico de −0,01 m.

La regresión ejecutada cubrió 36 pruebas de mapa, RSD real con rásteres
sintéticos, referencias verticales, nivel de agua y exportación: 36 aprobadas
y una prueba de Esri real omitida. La prueba focalizada posterior verificó
además el texto de confirmación y aprobó. No se validaron datum ni cotas reales.
