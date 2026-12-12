# Validación de EchoDZPRO v0.40

Windows, 12 de diciembre de 2026. R16, S17 y S18 con cobertura parcial.

Pasaron 811 pruebas de regresión, el arranque gráfico y 23 pruebas seleccionadas con Qt nativo. Registros locales windows-040.log y qt-040.log.

Desde Export se puede guardar SEG-Y original o filtrado (capas visibles), PNG sísmico en grilla nativa e interpretaciones en CSV, MAT, Shapefile ZIP o KMZ. Verificar el sistema de referencia antes de exportar. Los productos GIS omiten puntos sin ubicación o valor. El PNG de sección no es un mapa.

Los SEG-Y Rev 1 usan Float32 IEEE. Los huecos se escriben como ceros con máscara en cabeceras textuales extendidas. Otros lectores pueden mostrar esos ceros como amplitudes válidas. EchoDZPRO recuperó la máscara, ejes, coordenadas e identificadores en la relectura sintética y la reapertura de proyecto. Se probó la detección de alteraciones y la protección contra sobrescritura.

MATLAB leyó directamente los binarios sintéticos de 128 trazas por 64 muestras, originales y con ganancia y desplazamiento. Coincidieron las amplitudes y el intervalo de 125 microsegundos. Falta verificar la importación con ReflexW y la interoperabilidad de los productos con adquisiciones reales en aplicaciones externas. Conservar los originales.
