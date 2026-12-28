# v0.60.71 — fondo registrado en la escena 3D existente

El fondo registrado de RSD confirmado por el usuario se prepara en segundo plano y se incorpora como capas relativas a la escena existente, sin reemplazar el proceso. Las líneas nuevas se agregan ocultas para conservar la cámara, las mediciones y la visibilidad de las demás capas; se activan desde el árbol. La referencia sigue siendo profundidad relativa bajo cada transductor, no una batimetría ni un datum común. Una línea ya incorporada no se duplica y se rechaza añadir otro canal del mismo registro de forma inadvertida.

El cálculo comprueba la identidad del proyecto, el marco local y las posiciones de navegación antes de instalar los datos. Los fallos y la cancelación conservan la escena previa. Un cambio posterior del proyecto se informa como escena desactualizada. La proyección SideVu todavía necesita reconstruir la escena tras la advertencia correspondiente; su incorporación incremental sigue pendiente.

## Interfaz 3D y referencia SonarDZPRO

Se revisaron las herramientas y los menús contextuales del visor MATLAB. La barra lateral incluye cambio de tema claro/oscuro, copia del visor al portapapeles y medición entre dos puntos de referencias compatibles, con limpieza de mediciones desde el menú contextual. El mapa base 3D comienza desactivado y se habilita explícitamente; esto no modifica el mapa 2D. Las cortinas muestran el nombre original una sola vez y sus filtros se consultan con clic derecho. El menú permite alternar entre original y procesado sin modificar los datos. La funcionalidad polilínea y la consulta de coordenadas en vivo del visor MATLAB siguen pendientes; esta revisión no declara paridad completa.

Las cortinas sísmicas reciben la paleta y ajustes de visualización guardados para cada perfil; el contraste se estima por fuente y capa antes de reducir la geometría. Se transfieren los niveles exactos de la vista 2D activa cuando corresponden a la misma capa. No se han incorporado todavía las texturas de alta resolución independientes de la geometría: el detalle sigue limitado por el presupuesto de malla. Cuando se eliminan todos los filtros de una escena existente, la capa original conservada puede mantener sus ajustes anteriores de color; una reconstrucción de la escena los actualiza.

## Validación y limitación nativa

La regresión 2D dirigida aprobó 187 pruebas; las pruebas 3D seleccionadas con perfiles Dickson y RSD aprobaron 46 y omitieron una por ausencia de una segunda grabación configurada. La regresión 3D acumulada se interrumpió por una violación de acceso nativa de VTK durante una prueba de alineación de terreno. Las cuatro pruebas de ese módulo pasaron al ejecutarlas por separado, lo que no descarta un fallo intermitente relacionado con la secuencia completa. El ejecutable pasó el diagnóstico sintético de framebuffer en la GPU local AMD; eso no valida su presentación visual ni su estabilidad en otros equipos. La versión continúa siendo experimental.

Una secuencia reducida repetida de apertura y cierre de escenas también reprodujo un fallo al crear un contexto OpenGL en Windows. No se ha establecido la causa ni una corrección definitiva. Las ventanas 3D usan un icono propio naranja y amarillo; la ventana principal conserva su icono original.
