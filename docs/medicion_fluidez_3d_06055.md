# Mediciones iniciales de fluidez 3D

Entorno: Windows, AMD Radeon Graphics, ejecución Python con Qt/VTK del árbol
v0.60.55. Son observaciones de una máquina, no garantías ni comparación directa
con OpendTect. Los tiempos de Render no incluyen latencia completa del ratón ni
confirman el fin del trabajo de GPU o del compositor.

- RSD real reducido, cortina original de 9.984 puntos, área 913 × 704,
  80 llamadas de Render: mediana 3,48 ms, p95 4,17 ms. Carga de la escena
  exportada 214 ms; apertura y preparación de ventana aproximadamente 1.296 ms.
- DEM texturizado sintético de 512 × 512, 262.144 vértices y 522.242 caras,
  913 × 540: mediana 2,72 ms, p95 3,30 ms; actor generado en 87 ms. La capa
  visible y su número de caras se comprobaron. Es una escena sintética aislada.
- Árbol sintético de 250 trayectorias cortas: creación de escena 960 ms,
  preparación visual 808 ms y 10 cambios del grupo con mediana 14,96 ms y
  máximo 179,36 ms. Primera prueba con un perfil incluyó arranque en frío;
  varias mediciones se ejecutaron en un único proceso. El máximo no identifica
  por sí solo una causa ni representa una latencia típica del usuario.
- Creación de los puntos VTK de 19.528 posiciones reales: mediana 4,75 ms
  insertando punto a punto frente a 6,06 ms convirtiendo la lista a NumPy y
  copiándola. No se adoptó la conversión vectorizada.

Scripts reproducibles: `diagnostics/benchmark_3d_scene.py`,
`diagnostics/benchmark_3d_terrain.py` y `diagnostics/benchmark_3d_tree.py`.
Faltan escenarios combinados con múltiples capas y datos reales, medición de
interacción física, tiempos de cola de GPU, consumo de memoria y comparación
bajo condiciones equivalentes con OpendTect. Las pruebas no alteran las
adquisiciones originales ni establecen una interpretación científica.

Una segunda ejecución separó el primer cambio del grupo sintético de 250
trayectorias: el cambio síncrono (incluido Render) tardó 7,85 ms y el siguiente
`QApplication.processEvents()` 194,72 ms. Los nueve cambios posteriores dieron
entre 6,96 y 18,74 ms síncronos y entre 2,16 y 12,75 ms en eventos. Otra
repetición observó 7,67 ms y 172,53 ms, respectivamente, en el primer cambio.
Esto acota la pausa al procesamiento posterior de eventos en estas pruebas;
no identifica cuál evento la causa ni demuestra que sea igual con el ratón.
`diagnostics/benchmark_3d_tree_parts.py` conserva la prueba.
