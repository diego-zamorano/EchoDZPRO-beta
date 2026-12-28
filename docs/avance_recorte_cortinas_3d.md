# Recorte vertical de cortinas 3D — v0.60.52

El control **Clip curtain…** crea una capa de visualización independiente a
partir de una cortina seleccionada. Los límites se expresan en Z nativo de la
capa, en metros, antes de la colocación y la exageración vertical. La ventana
muestra la referencia de la cortina. Las caras se recortan sin conectar huecos;
los vértices y amplitudes en los bordes son interpolaciones de visualización,
no nuevas mediciones. El original permanece disponible. La selección de traza
se desactiva para la capa derivada porque un vértice interpolado no identifica
una traza original de forma inequívoca; se puede seleccionar desde la original.

El cálculo usa un trabajo cancelable entre operaciones VTK, con límite de
memoria. La exportación conserva la geometría derivada y su procedencia. La
regresión seleccionada aprobó 56 pruebas de recorte, cortinas, radar,
medición y exportación, con RSD y sísmica reales y comprobación de hashes.
Radar y colocación vertical se probaron con ejemplos sintéticos. Una prueba
heredada se ajustó para exigir un clic realmente identificable, porque la
misma falla ocurría en 0.60.51 cuando una cortina curva interceptaba el clic.
La validación no establece interpretación geológica ni equivalencia completa
con SonarDZPRO. El procesamiento VTK se cancela entre operaciones, no durante
una operación individual.
