# v0.36 - Deconvolucion sismica y navegacion

## S16

Layers > Add processing layer > 1D-Filter. Use Spiking deconvolution para predecir a una muestra o Predictive deconvolution para fijar el retardo en ms. El operador se estima por traza y por tramo finito. La longitud y el retardo se redondean a muestras. La longitud admite 2 a 512 coeficientes. Se requieren al menos dos veces la extension temporal del filtro. Un tramo aislado insuficiente queda como NoData. Los ceros se conservan si todo el tramo es nulo.

Sistema de autocorrelacion lineal con carga diagonal de 0.001 a 100 por ciento de la energia a lag cero. Se resta la prediccion causal, sin normalizar la salida. El operador tiene coeficiente inicial unitario y puede alterar la fase. Los valores iniciales son ejemplos editables, no una calibracion del lago Dickson. No hay equivalente sismico identificado en processSeismicChain217.m. Sigue pendiente la evaluacion interpretativa del resultado.

## C09 y S05

Se integra el arrastre de v0.29.5. Amplie el perfil y desplace el rectangulo rojo sobre la trayectoria. El seguimiento se reanuda al soltar. En cruces la posicion puede ser ambigua.

## Pruebas

Sistema de minimos cuadrados independiente con tres retardos, pulso exponencial y polaridad negativa desplazada, NaN y limites. En 48 trazas del TXT Dickson se comprueba finitud, independencia por bloque, persistencia y amplitudes intactas. Qt comprueba deshacer y navegacion en seis combinaciones. La primera regresion detecto desajustes de inventario al marcar C09/S05 parciales. Se sincronizo el validador con la matriz.

Windows. Regresion final con referencias originales: 762 pruebas superadas. Arranque GUI correcto y 19 pruebas adicionales de Qt nativo superadas.
