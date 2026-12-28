# Validación posterior del portable 0.60.68

El 23 de diciembre de 2026 se probó en Windows 11 el proceso 3D del ejecutable portable con los cuatro perfiles reales de Dickson de la incidencia. Se observaron en pantalla maximizada las cuatro navegaciones y cortinas, el mapa Esri relativo y el indicador de orientación. Se giró la escena con el ratón. El proceso se ocultó, reabrió y cerró con código de salida 0; los hashes de los cuatro TXT coincidieron antes y después.

Se probaron por separado dos líneas de fondo de RSD reales y escenas de RSD real con terreno o imagen sintéticos; estas referencias sintéticas no son elevaciones observadas. La batería de escena mixta empleó 32 trazas reales por modalidad y mantuvo aisladas las referencias incompatibles.

En una ubicación pública cerca de Zúrich, sin coordenadas de adquisiciones del usuario, cinco pruebas adicionales comprobaron la lectura de una, dos y cuatro teselas Copernicus, el cruce de sus bordes, la conservación de alturas en una escena exportada y el muestreo de imágenes Esri sobre el DEM. El DEM sigue siendo topografía terrestre, no batimetría.

Limitaciones: esta validación no constituye aceptación del visor 3D completo, una prueba de rendimiento prolongado ni validación en otro equipo. El archivo sísmico `Dickson2018-11-21_17-29-46to18-20-09_cut2.txt` repite coordenadas GPS en pares y la selección 3D no asigna una traza única cuando la posición es ambigua. Las funciones omitidas en la batería general necesitan sus propias pruebas.

Las verificaciones de sincronización entre 2D y 3D y de proyectos mixtos aportaron 17 pruebas aprobadas. Otras 22 pruebas cubrieron horizontes, dos velocidades, niveles de agua y waypoints, con RSD y picking reales disponibles. Se comprobaron también los cuatro perfiles completos con filtro FFT 100–700 Hz y hashes sin cambios.

Una medición breve de 20 giros con los cuatro perfiles sin filtrar y Esri activo, en este equipo y con la ventana maximizada, dio una mediana de copia de 16,3 ms, máximo de 61,3 ms, y render mediano de 1,4 ms. Son mediciones de esas operaciones, no una garantía de FPS ni una prueba sostenida; el máximo indica que pueden ocurrir tirones.

La batería final del código fuente registró 347 pruebas aprobadas y 49 omitidas por datos o servicios no configurados; parte de esos casos se ejecutó por separado con datos reales o servicios públicos y se documenta arriba. Desde la interfaz del ejecutable portable se recortó una cortina Traditional real de 256 trazas al intervalo de alcance acústico relativo [-12, -3] m y se exportó un archivo de escena. Dos pruebas posteriores leyeron ese archivo, verificaron la geometría y sus referencias y comprobaron los pasos de cámara sin cambiar el archivo exportado. El recorte es de visualización, no una medición ni una alteración del RSD.

Una tanda adicional con RSD, sísmica y GPR reales completó 33 pruebas de horizontes, actualización de escenas, SideVu, cortinas y superficies. Las pruebas mixtas se configuraron sin mapa en línea para no requerir servicios externos. Se observó una advertencia de desconexión de una señal de pyqtgraph al finalizar; no produjo fallos en esa ejecución.

La regresión 2D focalizada en proyectos, procesamiento y RSD aprobó 147 pruebas y omitió una por no proporcionar inicialmente el archivo real. Al volver a ejecutar la decodificación con `12MAR24-1523-01.RSD`, aprobaron sus 11 pruebas, incluida la anteriormente omitida. Esta selección no equivale a toda la batería 2D.
