# RSD real y terreno sintético — validación de desarrollo

En Windows, con VTK nativo y la grabación `12MAR24-1523-01.RSD`, la prueba
`tests/test_scene3d_real_rsd_terrain.py` cargó un GeoTIFF sintético en el CRS
local de la escena y colocó el fondo registrado en el visor. La prueba declara
expresamente como sintéticas tanto la cota constante de 100 m como el datum.
Los 100 píxeles NoData quedaron fuera de todas las caras; la capa de terreno y
la línea colocada estuvieron visibles en VTK y los hashes de ambos archivos no
cambiaron. Resultado: 1 aprobada.

En otra ejecución, las dos pruebas de fondo registrado con las grabaciones
`12MAR24-1523-01.RSD` y `12MAR24-1452-01.RSD` aprobaron (2 aprobadas). La
selección de pruebas de terreno y fondo con VTK dio 24 aprobadas y 2 omitidas;
estas dos se ejecutaron posteriormente con las rutas reales indicadas.

Esto verifica la integración en el árbol de desarrollo. No demuestra la
visualización física en pantalla ni valida alturas, datum o batimetría reales;
tampoco constituye una nueva prueba del ejecutable empaquetado con el DEM.
