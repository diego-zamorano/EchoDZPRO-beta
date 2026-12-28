# EchoDZPRO 0.60.44 — interfaz experimental 3D

El menú superior **3D**, inmediatamente después de Picking, reúne la apertura
del visor general, la proyección SideVu, el fondo RSD registrado y las escenas
guardadas. Sus acciones mantienen las mismas condiciones de disponibilidad y
no se duplican en View.

El visor sitúa el árbol de capas a la izquierda y las dos filas de controles
encima de la escena, siguiendo la organización general observada en
SonarDZPRO v3.122. Las filas permiten desplazamiento horizontal en ventanas
estrechas. Esta es una aproximación de la disposición, no una reproducción
completa de todas las funciones o controles visuales de SonarDZPRO.

La comprobación de un RSD real sobre un DEM sintético se documenta en
`validacion_rsd_dem_sintetico_06043.md`. Sus cotas y datum son ficticios. Las
limitaciones científicas y las condiciones experimentales de la v0.60.43
continúan vigentes; no se ha demostrado una batimetría real ni la paridad total.

En Windows se ejecutaron 95 pruebas de interfaz 2D, visor 3D, cámara,
captura y RSD real con terreno sintético: 95 aprobadas. Se utilizó VTK nativo;
la configuración del RSD real habilitó las pruebas correspondientes. El DEM
de esa prueba y la cota del transductor son sintéticos, no observaciones.
