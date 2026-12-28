# EchoDZPRO 0.60.59 — exportación experimental de superficies 3D

En el árbol del visor, clic derecho en una superficie interpolada y selección de
**Export interpolated surface as GeoTIFF…**. Se solicita resolución en metros.
Se utiliza el sistema proyectado local de la escena, sin pedir códigos al usuario;
si la referencia horizontal es desconocida, la exportación se bloquea.

La banda 1 contiene Z en metros y la banda 2 un control de calidad: 0 sin
cobertura, 1 válido y 2 intersecciones con alturas incompatibles. Las bandas y
metadatos guardan referencia vertical, procedencia y advertencia de interpolación.
Las alturas incluyen cualquier posición explícita de la capa, pero no la
exageración visual. La salida no constituye una nueva medición. Se muestrea el
centro de cada píxel: huecos menores que la resolución pueden no aparecer. El
muestreo no extrapola fuera de los triángulos. Se establecen límites de memoria,
trabajo y espacio disponible, cancelación y lectura de vuelta antes de reemplazar
el destino.

La función es experimental. La calidad depende de la geometría, la selección de
perfiles, sus referencias verticales y la resolución elegida. No se ha verificado
un datum de campo mediante la exportación ni debe interpretarse automáticamente
como batimetría medida. El visor 3D completo y su aceptación siguen pendientes.

Pruebas locales: 39 pruebas de regresión de superficie, sección, árbol y VTP;
6 pruebas del exportador, incluida una con dos RSD reales y cotas de transductor
simuladas, con verificación de hashes de las fuentes. Se verificaron referencias,
huecos, conflictos, cancelación, lectura de vuelta y ausencia de exageración.
