# Validación de EchoDZPRO v0.43.1

## Filtros

Processing > 1D Filter > FFT Band-pass muestra 100 Hz, 700 Hz y transición cosenoidal 10 % a 8000 Hz. Butterworth usa los mismos cortes y orden 4. La frecuencia de Nyquist limita las propuestas a tasas menores. Los campos numéricos compactos conservan hasta seis decimales en el formulario de filtros. Apply crea una capa y los cambios posteriores dentro de la misma ventana conservan el identificador. Close conserva el último ajuste aplicado. Para modificar una capa anterior, abrirla con doble clic. Las operaciones con diálogos especializados como migración, control de calidad y horizontes conservan su flujo propio.

Prueba nativa con el perfil de demostración. Tras aplicar 100/700/10 y 100/655.25/10, la ventana siguió visible con una capa. El ensayo automático comprueba también deshacer y mostrar la barra de picking, oculta al inicio.

## Smart Picking sísmico

El modo Reflector sigue la energía y el inicio de las reflexiones siguiendo smartTrack288 y smartSmooth288. Utiliza las capas visibles, los tiempos de las anclas y la ventana de suavizado de 21 trazas por defecto. Primer Enter para la banda de ±5 ms, segundo para aceptar, Esc para descartar. El naranja identifica inferencia en zonas débiles. El radio de la banda es visual. El seguimiento se limita al intervalo anclado y conserva huecos de muestras inválidas o trazas completamente silenciosas. Se conservan los modos anteriores de polaridad. El límite de selección es de 4000 trazas y 16 millones de muestras.

Se comparó la rutina de SonarDZPRO v3.122 en MATLAB con 301 trazas del TXT Dickson (posiciones 300 a 600 desde cero). Se usaron tres anclas nuevas en las columnas 1, 151 y 301 del segmento. Se seleccionaron máximos de amplitud absoluta dentro de una ventana temporal, sin interpretación geológica previa.

| Entrada común | Anclas en ms | Máxima diferencia absoluta en ms | Trazas débiles coincidentes |
|---|---|---:|---:|
| Original | 93.25, 112.125, 113.375 | 1.65 × 10⁻¹² | 59 |
| FFT de EchoDZPRO 100–700 Hz, 10 % | 78.875, 116.25, 110.875 | 1.64 × 10⁻¹² | 53 |

Se compararon las 301 posiciones en ambos casos y coincidió cada indicador de señal débil. En Windows se verificó la banda y la aceptación de 301 puntos del original. El ensayo compara el seguimiento sobre entradas idénticas. La identificación del reflector geológico requiere revisión del intérprete. La comparación cubre sísmica del segmento indicado. El picking acústico RSD mantiene su rutina. Los archivos locales de prueba en referenceSmart044 quedan fuera del ZIP.

Pasaron 825 pruebas, el arranque gráfico y 18 pruebas de Qt nativo. Se actualizó la auditoría de interacción para exigir la vista previa mediante Enter antes de aceptar. Registros windows-0431b.log y qt-0431b.log.
