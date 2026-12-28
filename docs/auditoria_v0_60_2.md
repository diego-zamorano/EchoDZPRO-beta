# v0.60.2 — Desarrollo experimental del visor 3D

Se incorporan cortinas sísmicas ORIGINAL y PROCESSED, horizontes sísmicos,
GPR, radar aéreo, alcance acústico Traditional/ClearVu y proyección SideVu de
ambos canales. Los marcos verticales no relacionados se muestran separados.
El usuario puede documentar un datum y altura común para superponer navegación
o el plano aproximado SideVu al terreno. Se agregan exageración vertical y
medición entre puntos en el mismo marco. Las medidas sobre geometría estimada
heredan sus supuestos; la proyección SideVu plana no es batimetría medida.

El radar aéreo usa provisionalmente el eje instrumental guardado; sumar el
delay ReflexW es una hipótesis seleccionable en Settings que exige procedencia.
Ninguna opción establece una corrección topográfica ni profundidad física.
La cortina GPR con cero desconocido muestra distancia equivalente instrumental,
no profundidad. El alcance acústico RSD se muestra como tal, no como
profundidad verificada. La vista de grupos de tres bytes conserva la
interpretación legacy de 16 bits, cuyo formato acústico no está validado.

Pruebas realizadas durante el desarrollo: 131 pruebas 3D aprobadas con VTK y
datos reales configurados; RSD Dickson Traditional, ClearVu y
SideVu, TXT sísmico Dickson original y pasabanda, GPR Cipreses y radar aéreo
CIPRE; se verificaron máscaras, geometría y conservación de hashes. El ejecutable
empaquetado abrió y cerró una escena sintética con sísmica, GPR, radar aéreo,
sonar, SideVu y horizontes, sin variables de Python. La verificación portátil
de filtros, CRS, GeoTIFF, RSD, radar y GUI pasó en el equipo de desarrollo.
La regresión 2D arrojó 1.498 aprobadas, 76 omitidas y dos fallos de identidad
de versión heredados de la entrega anterior; ambas pruebas fallidas pasaron
tras sincronizar versión de aplicación, metadatos y prueba a 0.60.2.

Faltan superficies 3D integradas y aceptadas, pickings de radar/RSD,
procesamiento 3D de radar/RSD, selección de picking para la proyección SideVu,
exportación 3D, alineación física completa de radar aéreo y prueba de campo de
los datos Copernicus en el visor. La medición es experimental. Esta versión no
es una aceptación del visor 3D completo ni sustituye ensayos en otro PC limpio.
