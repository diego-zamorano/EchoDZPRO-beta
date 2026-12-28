# EchoDZPRO 0.60.63 — ventana y perfiles 3D

El visor 3D se abre maximizado. Cerrar su ventana la oculta y conserva la escena,
la cámara, las capas, medidas y herramientas mientras el proyecto 2D permanezca
abierto. La opción 3D vuelve a mostrar la misma escena. Al cerrar el proyecto
termina el proceso; la retención no guarda automáticamente un archivo de escena.
Las escenas archivadas abiertas se conservan igualmente durante esa sesión.

La opacidad se ajusta mediante clic derecho sobre la capa o categoría y **Opacity**.
Una categoría aplica el valor a todas sus capas, incluso si están filtradas u
ocultas en el árbol. Se sustituyó la columna visible de opacidad. La geometría y
los datos no cambian.

La cortina sísmica procesada admite hasta 2 GiB estimados de espacio temporal,
con comprobación de espacio libre y cancelación. Antes el límite de 512 MiB
descartaba la capa filtrada del TXT Dickson de 6.497 trazas. Se advierte de manera
visible cuando se omite una cortina. La ventana programa un redibujado al
mostrarse o restaurarse para reducir el riesgo de una vista negra.

El plano satelital opaco podía ocultar las cortinas sísmicas situadas debajo:
con el perfil Dickson filtrado y un plano sintético se reprodujo que no había
ningún píxel visible de la cortina. Cuando la escena contiene cortinas, el plano
satelital comienza ahora con opacidad del 60 %, ajustable desde su menú. La misma
prueba comprobó que la cortina vuelve a contribuir al búfer gráfico. El plano
sigue siendo una referencia visual relativa, no una superficie topográfica.

En pruebas locales sin red, los cuatro TXT reales de Dickson filtrados con FFT
100–700 Hz generaron cortinas y sus píxeles modificaron el búfer gráfico. Se
verificó que los hashes de los cuatro archivos no cambiaron. Esto no reproduce
necesariamente la pantalla negra observada por el usuario ni certifica que esté
resuelta en todas las condiciones. El visor sigue siendo experimental y las
referencias verticales relativas no se convierten en cotas reales.

Incluye la corrección de Smart Picking y la comparación con la interpretación
manual descritas en `auditoria_v0_60_62.md`.
