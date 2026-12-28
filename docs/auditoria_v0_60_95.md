# Auditoría v0.60.95

Se agrega `Trace normalize by time window`: calcula RMS por traza en el intervalo de tiempo medido y aplica el factor a toda la traza. La ganancia está acotada; las ventanas sin muestras válidas o sin energía dejan la traza intacta. La operación modifica amplitudes relativas y puede amplificar ruido. No se admite en SEG-Y con retardos variables.

En el SEG-Y de Todos los Santos, la normalización previa de traza completa daba una mediana RMS visible aproximada de 1.025 en trazas 2901–4000 y 29 en 5801–6000, usando el flujo FFT 100–700, mute sobre 50 ms y el picking disponible, y Energy decay 6/20. La ventana 0–400 ms llevó ambas medianas a aproximadamente 1.000, usando factores medianos de aproximadamente 1,42 y 7,45. Las cifras son de una muestra de 64 trazas por intervalo; la forma exacta del taper del picking en la captura no pudo verificarse. La comparación visual usa la misma escala de color. Los hashes de las fuentes se conservaron.

La etiqueta `V.E` estima la escala horizontal solo a partir de parejas de coordenadas medidas y consecutivas del intervalo visible cuando hay huecos; no completa GPS. Muestra `≈` y explica la limitación. En el SEG-Y real hay 6.209 coordenadas válidas de 6.227 trazas y se verificó el ajuste de V.E a 1×. Con navegación insuficiente se mantiene N/A.

Regresión integrada: 229 pruebas aprobadas y tres omitidas por otras fuentes no configuradas. Se probaron valores independientes, máscara, ventanas sin energía, procesamiento por bloques, edición, perfil real y el ajuste V.E de ese perfil. No se ha probado en otro equipo.
