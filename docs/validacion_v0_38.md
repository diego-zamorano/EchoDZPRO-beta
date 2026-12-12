# v0.38 - Anotaciones, medidas y multiplos

## Operacion
- View > Water-bottom multiples (diagnostic)... permite elegir explicitamente el horizonte del fondo y la sensibilidad. En cian se indican TWT de orden 2, 3 y 4. En rosa se muestran candidatos con soporte de energia y continuidad de residuos sobre las trazas originales. No son picks aceptados ni prueban por si solos una reverberacion. Vista temporal, sin modificar la pila ni la interpretacion. Al cambiar de catalogo se retira. El calculo requiere IDs crecientes, eje de tiempo uniforme y TWT referido al origen fisico apropiado.
- AB muestra diferencia de TWT en ms y las componentes en metros del modelo de una o dos capas. Sin referencia horizontal solo se informa la vertical estimada. No equivale a elevacion.
- Edit > Clear all annotations in this view... borra trazos y marcadores de la vista con confirmacion y deshacer. Se conservan las demas vistas, los horizontes y los ficheros exportados.
- Waypoint conserva el GPS superficial como opcion inicial. SideVu permite Estimated bottom si existen una muestra valida, profundidad positiva, registro temporal y desplazamiento GPS suficiente. La estimacion usa el rango oblicuo nativo, hipotesis de fondo plano y rumbo local GPS, sin compensar deriva del transductor. El KMZ incluye registro, muestra y canal. Un triangulo indica este punto en el mapa proyectado. En TXT la opcion WGS 84 confirmada por archivo tambien habilita exportar posiciones.
- Merge recorta trazos en los bordes y traslada las marcas al intervalo combinado en TXT o SEG-Y. Es necesario conservar el archivo auxiliar .merge.json vinculado al hash. Se admiten archivos anteriores sin marcas.

## Evidencia
Windows, MATLAB R2026a. Para repetir la comparacion, ejecutar tests/reference_multiples.m en un directorio de trabajo temporal con las dos funciones originales de SonarDZPRO en la ruta. Definir ECHODZPRO_MULTIPLE_REFERENCE con la ruta a multiples.mat. En 64 trazas sinteticas con huecos, las tres predicciones, las mascaras y los 184 candidatos (60, 62, 62) coincidieron con MATLAB. No se atribuyen detecciones geologicas al lago.

RSD 12MAR24-1523-01, indice 2100 en ambos canales. En una muestra al 85 por ciento del recuento del ping, la distancia geodesica entre GPS y punto estimado coincide con 11.5674358 m de rango horizontal, en direcciones opuestas. Es una comprobacion geometrica. No se dispone de una posicion observada independiente del objeto. Los ensayos de union cubren seleccion parcial de fuentes, reordenacion cronologica, reapertura, sesion y proyecto.

Durante el desarrollo se corrigieron un error de indentacion en reapertura y la importacion de PingDepth en la prueba. El primer ensayo grafico situaba los multiplos fuera del rango temporal de la demo. Se verifico el caso fuera de rango por separado y se uso un horizonte dentro del intervalo para el ensayo grafico.

Regresion final en Windows con ambos conjuntos de referencias MATLAB, RSD y TXT locales. 793 pruebas superadas, arranque GUI correcto y otras 18 pruebas con Qt nativo superadas.
