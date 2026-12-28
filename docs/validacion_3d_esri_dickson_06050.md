# Imagen Esri 3D y navegación sísmica de Dickson

Se ejecutó `tests/test_scene3d_real_seismic_esri.py` con el TXT real
`Dickson2018-11-21_17-29-46to18-20-09_cut2.txt` y la autorización previa
para solicitar a Esri índices de teselas de Dickson. El flujo envió las claves
de tesela; no envió el archivo, su nombre ni amplitudes. La prueba solo se
habilita explícitamente para ese perfil y comprueba la zona antes de iniciar
la solicitud.

La navegación y el plano de imagen se mostraron como capas visibles; los
límites del plano cubrieron los puntos representados. Se verificaron colores
de la imagen recibida, atribución Esri y referencia relativa en una escena
exportada y reabierta. El hash del TXT no cambió. La prueba final aprobó.

El plano de imagen tiene un desplazamiento gráfico de −0,01 m y no es un DEM,
una superficie de agua ni una cota. Esta comprobación no mide la precisión
absoluta de la ortoimagen ni valida la referencia vertical de la sísmica.
La prueba se añadió al árbol de desarrollo después del ZIP de la 0.60.50.
