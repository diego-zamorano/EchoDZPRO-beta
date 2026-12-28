# Navegación RSD real sobre terreno e imagen sintéticos

Se comprobó la navegación de `12MAR24-1523-01.RSD` usando sus coordenadas
geográficas y una escena métrica local. Para la prueba se generaron un DEM y
una imagen RGB **sintéticos**, georreferenciados alrededor de la trayectoria;
no son cotas medidas ni imágenes satelitales. No se realizaron solicitudes de
red. La comparación comprobó la transformación inversa frente al GPS original,
el muestreo de colores frente a lecturas independientes del GeoTIFF, la
exclusión de caras sobre nueve píxeles NoData, y la exportación y reapertura
de los colores y la procedencia. Los hashes del RSD y de ambos rásteres no
cambiaron. El datum vertical del DEM permaneció como desconocido.

La primera versión de la prueba alineaba los centros del DEM exactamente sobre
bordes de píxeles RGB; diferencias mínimas de redondeo entre transformaciones
elegían un píxel adyacente. Se cambió la resolución de la imagen sintética
para comparar puntos interiores a píxeles, donde la referencia es inequívoca.
La prueba final aprobó, al igual que las 13 pruebas seleccionadas de imagen y
terreno. Esto no valida la georreferenciación de imágenes satelitales reales,
la precisión del GPS ni la relación vertical de la navegación con el terreno.
