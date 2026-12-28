# EchoDZPRO 0.60.48 — uniones de terreno 3D

Los bordes Copernicus adyacentes y compatibles se conectan mediante triángulos
de visualización entre centros válidos. No se generan alturas nuevas; las
celdas que tocan NoData permanecen vacías. Las cuadrículas incompatibles no se
unen y se informa la costura. Pueden permanecer huecos pequeños en esquinas de
cuatro teselas. Véase `avance_union_teselas_3d.md` para el alcance y las pruebas.

Se verificó el flujo numérico con dos teselas reales contiguas de una ubicación
pública ajena al proyecto, y el registro de un RSD real sobre DEM y RGB
sintéticos, sin transferir sus coordenadas. Las pruebas no validan una
batimetría, una imagen satelital real del usuario ni la referencia vertical
del perfil. La unión y el visor siguen siendo experimentales.
