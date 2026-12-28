# Prototipo de selección adaptativa de navegación

`scene3d/adaptive_navigation_prototype.py` es independiente del visor y no cambia su comportamiento. Para cada intervalo de una trayectoria conectada, mide en todas las trazas suministradas la desviación XY respecto de la interpolación lineal por **índice de traza**, como en las UV actuales. Divide el intervalo de peor error hasta cumplir la tolerancia o agotar las columnas disponibles. Mantiene los extremos de cada segmento, no conecta huecos y omite segmentos de un punto que no pueden formar una cortina. Informa el error máximo logrado y si alcanza la tolerancia; si no puede verificarlo por presupuesto de trabajo, falla explícitamente. La función admite cancelación periódica y limita memoria y evaluaciones.

Cinco pruebas CPU comprobaron trayectoria curva, velocidad irregular sobre línea recta, discontinuidades, límites insuficientes, comparación con un cálculo independiente, cancelación y datos inválidos. El límite se refiere solo a las posiciones proyectadas suministradas: si se entregan puntos ya reducidos, no certifica las trazas omitidas. Tampoco cubre precisión GPS, cuantización de textura, errores verticales o renderizado.

`diagnostics/benchmark_adaptive_navigation_06075.py` probó los cuatro TXT Dickson con el mismo presupuesto de columnas que el escenario actual de cuatro perfiles, cada uno con original y procesado. La trayectoria completa cabía dentro de las 50.000 posiciones de escena. El máximo se verificó con un cálculo independiente en cada traza interior:

| Perfil | Columnas | Máximo uniforme | Máximo adaptativo |
|---|---:|---:|---:|
| 18-36-55 | 60 | 2,047 m | 1,426 m |
| 18-53-42 | 57 | 5,213 m | 1,431 m |
| 17-29-46 | 102 | 4,107 m | 2,314 m |
| 201811_trz | 44 | 7,536 m | 3,329 m |

Ni la tolerancia de 0,25 m ni la de 1 m se alcanzó con esos presupuestos. Los tiempos medidos para la selección, sin lectura, proyección ni render y con otras tareas potencialmente activas, fueron aproximadamente 3–8 ms por perfil. No se ha probado que distribuir de otro modo el presupuesto de malla conserve la visibilidad de NoData ni que el flujo 3D, el recorte o la exportación soporten esta selección; todo ello queda pendiente antes de su integración.
