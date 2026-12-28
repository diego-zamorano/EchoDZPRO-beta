# EchoDZPRO 0.60.51 — marcadores de cámara 3D

El botón Viewpoints… permite guardar hasta 20 posiciones de cámara con nombre
por escena abierta. Recuperarlas restaura también la exageración vertical. Para
evitar aplicar coordenadas a otra referencia, se exige que sigan visibles las
mismas capas y que no haya cambiado la referencia o colocación vertical. Los
marcadores son temporales: no se guardan en el proyecto ni en archivos de
escena y se pierden al cerrar o reconstruir el visor. También están disponibles
en el visor de escenas guardadas. La opción anterior de un solo marcador usa
las mismas comprobaciones.

La regresión seleccionada de cámara, actualización, reapertura, mapa,
medición y RSD real aprobó 33 pruebas; una prueba de Esri real quedó omitida.
Una ejecución focalizada posterior aprobó 7 pruebas de cámara y reapertura.
La prueba de Dickson con Esri autorizada figura en
`validacion_3d_esri_dickson_06050.md`. Esta versión sigue siendo experimental;
los marcadores no convierten coordenadas ni validan cotas o datum.
