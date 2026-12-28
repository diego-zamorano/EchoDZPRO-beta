# EchoDZPRO 0.60.49 — superposición RSD y mapa 3D

El botón **RSD + satellite (relative)** permite, tras confirmación explícita,
mostrar el fondo registrado RSD junto a la imagen satelital en un plano de
visualización relativo al transductor. No se infiere nivel de agua, terreno,
batimetría, datum, calado ni diferencia de altura entre registros. La imagen
no es un objetivo de medición. La advertencia figura en la vista, la captura
y la procedencia de las capas visibles exportadas. Por defecto las capas
siguen aisladas. La opción requiere disponer de fondo registrado e imagen.
El plano usa un desplazamiento gráfico de −0,01 m respecto del cero para que
las líneas no queden ocultas; ese valor no es una medición ni un calado.

Los encuentros de cuatro teselas DEM con cuadrículas compatibles y valores
válidos se cierran con dos triángulos de visualización, sin añadir alturas.
Las esquinas con NoData o cuadrículas incompatibles permanecen abiertas.

Se ejecutaron 53 pruebas de mapa, RSD, referencias verticales, nivel de agua,
SideVu y exportación; una prueba de Esri real quedó omitida. Una prueba con
RSD real usó imagen sintética local y conservó el hash de la fuente. Las 14
pruebas focalizadas posteriores incluyeron la superposición, un RSD real y
las costuras de terreno. Los cuatro límites DEM se verificaron con teselas
públicas en una ubicación ajena al proyecto; véase `avance_union_teselas_3d.md`.
No se ha validado la alineación vertical real ni una batimetría medida.
