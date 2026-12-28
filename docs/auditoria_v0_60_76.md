# v0.60.76 — enfoque de cortinas 3D

Una prueba visual del portable 0.60.75 con RSD, sísmica Dickson, GPR y radar aéreo completos mostró que, al cambiar de la cortina aérea al GPR, el perfil podía quedar fuera del encuadre. Al activar una cortina que oculta otra por incompatibilidad de referencia vertical, el visor ajusta ahora la cámara a la nueva selección. La regresión con cuatro archivos reales usa 32 trazas por archivo; no sustituye la comprobación visual del portable con perfiles completos.

El visor advierte que la malla de cortinas simplifica la navegación. Un análisis de cuatro perfiles sísmicos Dickson halló diferencias de hasta 7,54 m en las posiciones representadas por la malla reducida en una configuración ensayada; las amplitudes originales no se modifican. Véase `diagnostico_error_lateral_texturas_06075.md`. El selector adaptativo en `prototipo_navegacion_adaptativa_06075.md` permanece aislado y no garantiza una tolerancia de 1 m con el presupuesto evaluado.

La estabilidad WGL de secuencias complejas, las texturas radar y la precisión geométrica completa siguen pendientes. Esta versión es experimental.
