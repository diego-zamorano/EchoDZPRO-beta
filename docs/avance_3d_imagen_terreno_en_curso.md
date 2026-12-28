# Mapa 3D: muestreo adicional de imagen en desarrollo

Al aplicar al DEM una imagen RGB local o un mosaico satelital Esri, el visor subdivide de forma lineal las caras existentes hasta dos veces, sujeto a un presupuesto de memoria y vértices. Después muestrea la imagen en los nuevos vértices de visualización. Esto puede conservar detalles cromáticos que quedaban entre los vértices originales, pero no garantiza la resolución completa de la imagen ni añade mediciones de elevación. Si el presupuesto no permite subdividir, se conserva la malla anterior. No se crean triángulos en los huecos del DEM; las caras sin cobertura de imagen fiable permanecen neutras.

El DEM original se conserva como referencia para las operaciones del visor; la subdivisión se utiliza únicamente en la representación de la imagen y se documenta en la capa exportada. La interpolación y la comprobación de cobertura siguen siendo aproximaciones visuales. No se convierte el datum vertical.

Durante el desarrollo pasaron 34 pruebas de imagen, terreno, interfaz, exportación e importación y otras 16 pruebas seleccionadas, incluyendo un mosaico Esri simulado, cancelación y presupuestos. La imagen local usada para la prueba es sintética. La regresión completa 3D aprobó 250 pruebas. Las nuevas funciones no se han probado manualmente en el ejecutable ni en otro equipo.
