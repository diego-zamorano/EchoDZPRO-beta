# Auditoría v0.65

Los detalles visibles en el visor 3D se conservan durante el movimiento y se actualizan después. La primera apertura muestra el perfil activo y los tracks. El DEM de Copernicus permite resolución 30/90 m o combinación, colores de elevación, malla, imagen satelital y exclusión de lagos y mar mediante su máscara WBM. El margen en kilómetros se aplica alrededor de la extensión de los recorridos. La superposición de perfiles sísmicos sobre el DEM es solo visual: no constituye una referencia vertical común y las mediciones 3D se deshabilitan mientras esté visible.

El proyecto guarda los componentes 3D compatibles y un recurso de terreno adyacente al archivo .echo. Mantener ambos juntos. Se advierte antes de guardar componentes todavía no persistidos, como la posición vertical declarada, posición SideVu y nivel de agua. La restauración requiere que coincida la referencia espacial del proyecto.

Trace range se aplica a los filtros compatibles, sin modificar las trazas exteriores; los filtros espaciales y migraciones usan el contexto de entrada completo. El descarte y reparación de trazas y dropout no admiten aún esta opción, que aparece deshabilitada con explicación. Durante la selección por clic, el diálogo se vuelve semitransparente. La información de traza y coordenadas permanece activa al pasar el cursor por el perfil, incluso con un diálogo de filtro abierto.

La máscara Copernicus y el terreno se ensayaron con datos reales de Todos los Santos. La comprobación de interacción modal utilizó entrada nativa de Windows y entorno de desarrollo. La calidad del detalle y los tiempos de la interfaz completa dependen de hardware y datos. El funcionamiento en otro equipo requiere prueba independiente.
