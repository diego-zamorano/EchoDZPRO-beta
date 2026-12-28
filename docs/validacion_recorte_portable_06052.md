# Validación de recorte 3D en el portable 0.60.52

Se abrió `12MAR24-1523-01.RSD` en el ejecutable portable de Windows. Desde
3D > 3D navigation viewer se seleccionó la cortina Traditional original y
se aplicó Clip curtain con Z nativo de −12 a −3 m. La interfaz creó una fila
independiente para el recorte y conservó la original. La escena exportada se
reabrió desde el propio portable como una instantánea de solo lectura.

La lectura posterior del archivo de prueba confirmó seis capas, una cortina
recortada de 4.990 vértices con límites de −12 y −3 m (tolerancia 10⁻⁵ m),
procedencia de interpolación y ausencia de identificadores de traza asignados
a vértices interpolados. La cortina original mantuvo su rango de 0 a −24,118 m.
La prueba `test_scene3d_portable_clip_roundtrip.py` aprobó estos controles con
`ECHODZPRO_TEST_PORTABLE_CLIP` apuntando a la escena generada.

La captura automatizada de la ventana no registró la superficie OpenGL. Una
renderización VTK de la escena exportada desde el entorno Python sí mostró la
cortina y los ejes; esto no prueba por sí solo la presentación en el compositor
de escritorio ni la apariencia en otro equipo. En vista completa, la cortina
aparece muy delgada por la proporción entre el recorrido de más de 2 km y los
9 m del intervalo vertical. Los controles de cámara y exageración permiten
inspeccionarla. No se valida interpretación geológica ni datum vertical.
