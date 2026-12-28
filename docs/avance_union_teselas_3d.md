# Unión de teselas DEM en desarrollo

La generación de terreno Copernicus conectaba previamente cada tesela como
una malla independiente, por lo que quedaba una costura aun entre bordes con
datos válidos. En desarrollo se conectan ahora los centros de píxeles vecinos
mediante triángulos de visualización, solo cuando las teselas son adyacentes,
de igual resolución y sus cuadrículas de borde coinciden. No se crean nuevas
alturas. Una celda de unión se omite si cualquiera de sus cuatro vértices es
NoData. Los bordes incompatibles quedan abiertos y se advierten en la capa.

Las pruebas verifican bordes este y norte, orientación de triángulos, NoData,
cuadrículas y resoluciones incompatibles, cancelación, y conservación de la
malla y procedencia tras exportación y reapertura. La regresión seleccionada
de terreno, imagen y un perfil RSD real pasó con 41 pruebas; se añadieron y
ejecutaron después 10 pruebas de costuras y exportación. Comparten pruebas.
Una prueba adicional aprobó con dos teselas Copernicus reales contiguas en una
ubicación pública fija, ajena a los perfiles del proyecto. Verificó caras que
cruzan el borde, 60 alturas frente a lecturas del GeoTIFF y los hashes de las
dos fuentes. Esa prueba no descargó datos para coordenadas del usuario. La unión
no agrega una validación de batimetría ni convierte referencias verticales.
Las esquinas donde coinciden cuatro teselas pueden conservar huecos pequeños.

Este cambio se incorpora a la versión experimental 0.60.48.

## Esquinas de cuatro teselas, en desarrollo posterior

Se añadieron dos triángulos en el centro de una unión de cuatro teselas solo
cuando las cuatro cuadrículas de borde son compatibles y los cuatro valores
de esquina son válidos. Si falta un valor o cambia una resolución, la esquina
permanece abierta. No se añaden alturas y la orientación de las caras coincide
con la malla original.

La prueba del flujo completo con cuatro rásteres sintéticos comprobó también
exportación y reapertura. La regresión seleccionada de costuras, adquisición,
terreno, imagen, exportación y un RSD real terminó con 57 pruebas aprobadas.
Una prueba con cuatro teselas Copernicus reales alrededor de un punto público
ajeno al proyecto verificó los dos triángulos centrales, alturas comparadas
con los archivos, área no nula, orientación y hashes antes y después de
releerlos. Su primera versión
supuso incorrectamente que la esquina de píxel coincidía con el grado entero;
la prueba final identifica las caras por la tesela de origen de cada vértice.
Esta mejora de esquina se incorpora a la versión experimental 0.60.49.
