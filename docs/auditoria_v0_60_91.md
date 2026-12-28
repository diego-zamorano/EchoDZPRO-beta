# Auditoría v0.60.91

Cut y Merge muestran el nombre del perfil y la traza más cercana bajo el cursor, incluyendo tracks secundarios. La detección usa distancia en píxeles y no altera la selección ni los datos.

El mapa reconoce el JPEG de indisponibilidad observado de Esri y los fallos de solicitud. Solicita teselas ascendentes hasta hallar cobertura y mantiene las imágenes más detalladas encima de las menos detalladas. La identificación del aviso depende de la respuesta observada de Esri; si el proveedor modifica dicha imagen podría ser necesario actualizarla. La imagen alternativa no incrementa el detalle real.

Pruebas locales: 22 pruebas de interfaz Cut/Merge, fallback y mapa aprobadas. La muestra pública de Esri en nivel 19 fue inspeccionada para identificar la respuesta de indisponibilidad. No se ha verificado en un equipo limpio ni todos los lugares y proveedores.

