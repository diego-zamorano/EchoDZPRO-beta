# EchoDZPRO 0.60.47 — diagnóstico gráfico 3D

El diagnóstico sintético compara el framebuffer con y sin el indicador de
orientación, y después con y sin el terreno. Así, la variación de colores del
indicador no puede ocultar que el terreno sea invisible. Se incluyen pruebas
negativas con terreno transparente y con el indicador desactivado.

Ocho pruebas de diagnóstico, cámara y captura aprobaron en Windows con VTK
nativo. Esta comprobación no verifica el compositor de escritorio, la
interpretación de datos reales ni la precisión científica del visor.
