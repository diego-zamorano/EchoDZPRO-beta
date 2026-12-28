# v0.60.33 — Aviso de escena 3D desactualizada

El visor 3D conectado muestra un aviso cuando cambian archivos, identidad de perfiles, coordenadas o CRS, procesamiento, horizontes, waypoints o parámetros de visualización sísmica o radar utilizados para construir la instantánea. El aviso también aparece en la leyenda del PNG exportado. Volver exactamente al estado capturado mediante Undo retira el aviso. Cambiar solamente el perfil activo no debería activarlo; se comprobó con un proyecto mixto real.

La detección compara identidades y configuraciones de la sesión capturadas al crear la escena, sin releer ni modificar las adquisiciones. Se agrupan las comprobaciones con un temporizador para evitar trabajo repetido durante cambios rápidos. El aviso no implica que la escena se haya actualizado ni valida su interpretación. Los cambios de paleta no se vigilan por este mecanismo. La reconstrucción todavía requiere cerrar y volver a abrir el visor; el trabajo 3D local no se guarda automáticamente.

Las pruebas abarcan cambio y Undo de horizontes, comunicación entre procesos, activación de perfiles, leyenda de PNG, apertura de escenas guardadas y un proyecto mixto RSD/sísmica. El visor sigue siendo experimental.
