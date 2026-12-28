# Aproximación lateral de cortinas con textura

Se comparó la posición XY de trazas reales con la interpolación lineal por índice de traza entre las columnas de malla que usa actualmente `seismic_curtain`. Las coordenadas se proyectaron a la misma proyección local de la escena. No se modificaron datos ni se utilizó GPU. El cálculo es reproducible con `diagnostics/texture_lateral_error_06075.py`, pasando la carpeta de los cuatro TXT Dickson.

| Escenario | Perfil | Columnas | Mediana XY | P95 XY | Máximo XY | Máximo perpendicular |
|---|---|---:|---:|---:|---:|---:|
| Un original, 10.000 vértices | 17-29-46 | 129 | 0,765 m | 1,854 m | 3,635 m | 3,550 m |
| Cuatro originales y cuatro procesados, 6.250 vértices por cortina | 18-36-55 | 60 | 0,552 m | 1,290 m | 2,047 m | 1,371 m |
| Idem | 18-53-42 | 57 | 0,516 m | 1,209 m | 5,213 m | 1,657 m |
| Idem | 17-29-46 | 102 | 0,835 m | 1,991 m | 4,107 m | 3,474 m |
| Idem | 201811_trz | 44 | 1,154 m | 3,593 m | 7,536 m | 7,464 m |

Los valores corresponden a una comparación ideal de traza frente a la posición interpolada de su celda de navegación, antes de cuantizar la textura a texeles. No son un error medido en pantalla ni incluyen efectos de tamaño de pixel, perspectiva o precisión del GPS. Las trazas de extremos compartidos figuran dos veces en los cuantiles; se omiten pares que crucen segmentos o GPS inválido. Una segunda ejecución con `--visible-cells` construyó las cortinas originales usando la máscara completa y conservó solo intervalos con alguna cara visible: los valores de la tabla no cambiaron. Esto no comprueba que cada muestra de cada intervalo sea visible ni inspecciona la máscara de la capa procesada. El error representa la aproximación visual de la geometría y la asignación de textura, no una modificación de amplitudes o coordenadas originales.

Una solución requiere conservar los vértices de navegación necesarios o subdividir adaptativamente según una cota XY verificada frente a las trazas originales, con límite explícito de vértices, memoria y tiempo. El presupuesto de 50.000 vértices por escena y las máscaras de discontinuidad deben seguir siendo efectivos; cuando no se cumpla la cota bajo el presupuesto, informar la precisión alcanzada o evitar presentar la textura como localización precisa. La interpolación vertical, los retardos de radar, la alineación a terreno y el recorte requieren sus propias comprobaciones.
