# Validación de EchoDZPRO v0.43.2

La barra superior ofrece Picking > Add Horizon. El selector de horizonte muestra un círculo. El lápiz activa Manual Picking y la varita activa Smart Picking. El botón de ajustes y Picking > Picking Settings comparten Load Picking, Save Picking y Export Picking. Layers conserva añadir, editar y eliminar. Edit conserva Undo y Redo con sus atajos.

Los colores son únicos dentro del catálogo activo. Si un proyecto anterior o un horizonte importado repite un color, se conserva la primera aparición y se asigna otro color al duplicado. La selección manual de un color ocupado se rechaza.

## Interpolación manual

Se revisaron sonarMain3122.m, seismicMultiPicking398.m, rsdMultiPicking3100.m y sdz365_applyRsdPickingAnchors.m. Un clic repetido en una traza sustituye el anterior. Enter confirma el segmento y Esc lo cancela. Se interpola linealmente entre trazas, excepto en el fondo P1 RSD, donde se usa el reloj de adquisición si es finito y estrictamente creciente. Con reloj ambiguo se utiliza el índice de traza. La edición se limita al horizonte y canal activo. El legado también propagaba el fondo al otro canal RSD en ciertos casos.

Resultados verificados con interp1 en MATLAB y con las pruebas de Python. Las anclas sísmicas repetidas producen 20, 21, 22, 21 y 20 ms. El reloj irregular 0, 1 y 4 con extremos de 1 y 3 metros da 1, 1.5 y 3 metros. Los huecos sin soporte de muestras quedan excluidos.

## Exportación

Se elige el porcentaje de puntos con posición válida del horizonte activo. El recuento se redondea al entero más próximo, con mínimo de uno. Para un solo punto se toma el central. Con dos o más se conservan los extremos y se seleccionan índices equiespaciados en orden de traza. El texto XYZ tiene cabecera y tres columnas separadas por tabuladores. X e Y usan el sistema horizontal de origen. Z es profundidad acústica en metros o tiempo de ida y vuelta en milisegundos. El Shapefile de puntos se entrega como ZIP con sus archivos auxiliares. El KMZ contiene puntos convertidos a WGS84. El valor del horizonte y la unidad se conservan como atributos.

Prueba con horizonte sintético sobre el BIN de 8287 trazas de Dickson y su CSV EPSG:32718. Al 0.1 % los tres formatos dieron 8 puntos. Las coordenadas del Shapefile coincidieron con XYZ y las del KMZ con la transformación a WGS84 dentro de 10⁻¹⁰ grados. También se verificó el diálogo de exportación de Windows. El ensayo de 100 % conserva todos los puntos interpretados con ubicación y omite aquellos sin posición válida.

Pasaron 829 pruebas, el arranque gráfico y 21 pruebas de Qt nativo. Registros windows-0432b.log y qt-0432b.log.
