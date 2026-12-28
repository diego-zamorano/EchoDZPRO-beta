# Auditoría v0.60.96

Make equidistant traces se ofrece en Processing para sísmica y radar; genera un SEG-Y derivado con el procesamiento visible aplicado, no una capa editable. Los archivos originales no se alteran. Admite traza más cercana e interpolación lineal, con espaciado métrico y umbral de salto GPS configurable. La traza más cercana conserva muestras medidas, pero sus posiciones no son exactamente equidistantes. La interpolación cambia amplitudes.

Los huecos se conservan sin coordenadas ni amplitudes medidas. La distancia recta entre extremos estima una cota inferior de su longitud; se incluye al menos una traza vacía incluso si el hueco es menor que el paso, por lo que puede haber una traza adicional. Los huecos en los extremos no tienen distancia estimable. Un salto GPS mayor que el umbral también se trata como hueco. Los puntos finales no tienen que coincidir con la malla.

Los pickings compatibles se remapean y guardan aparte. Las anotaciones y waypoints no se transfieren. El SEG-Y se acompaña de un archivo de procedencia y, si corresponde, uno de picking: conservarlos juntos. Otros lectores pueden representar NoData como cero. La sísmica se exporta a Float32 y el radar a Float64; nearest en sísmica rechaza valores no representables exactamente y linear redondea a Float32. Los retardos variables por traza y ciertos recortes ReflexW no se admiten sin referencia temporal validada.

Verificación real: TXT sísmico Todos los Santos, 669 trazas a 107 con paso 2 m; SEG-Y de 6.227 trazas con FFT y normalización, paso 1 m, produjo 2.349 trazas con 9 columnas NoData. También se comprobaron ambos métodos con GPR Cipreses real, exportación y lectura de vuelta. Los hashes de las fuentes se conservaron. Pruebas sintéticas cubren máscaras, huecos, presupuesto de memoria, cancelación, pickings y reapertura de proyecto. La validación en otro computador no se ha realizado.

Regresión integrada: 268 aprobadas y 2 omitidas por datos de referencia no disponibles.
