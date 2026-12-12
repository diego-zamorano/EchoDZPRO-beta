# v0.37 - Migracion temporal 2D y diagnosticos

## Uso

En Layers, seleccione Add processing layer > Time migration en un perfil Seismics. Indique velocidad en m/s, semiapertura y salto maximo en metros. El modelo de tiempo es de separacion nula, tiempo absoluto emisor-receptor o tiempo relativo a la llegada directa. El angulo cero fija la apertura. Confirme el origen de tiempos y la separacion antes de aplicar. Puede comparar de una a doce velocidades en una ventana de hasta 97 trazas y 768 filas de salida, con las trazas de entrada completas. Los indicadores de enfoque, coherencia, entropia y RMS usan soporte comun. El usuario decide la velocidad. La previsualizacion no modifica el perfil.

La capa usa la distancia del eje o de las coordenadas completas. Un espaciado nominal positivo declarado reemplaza los pasos medidos, conservando los cortes por saltos conocidos. Sin referencia metrica completa se requiere confirmacion del espaciado nominal. No se interpola sobre muestras faltantes. Estaciones aisladas conservan su entrada. Los bloques de salida conservan vecinos y trazas coincidentes. El limite de memoria rechaza aperturas excesivas. Una migracion por pila, sin pegado entre perfiles. Guardado de parametros, ocultacion, edicion, historial y recorte usan el modelo de capas.

## Alcance cientifico

- Kirchhoff normalizado con semiderivada por intervalo valido, oblicuidad, divergencia, pesos por estacion y taper. Suma normalizada sin correccion de fase como segunda opcion. Ninguna estima amplitudes verdaderas. Opciones de apertura angular y antialias local.
- La suma experimental de separacion nula conserva doble precision en la interpolacion. En los huecos se protege la mascara de destino y se omiten contribuciones invalidas. Esta proteccion difiere del prototipo experimental en presencia de NaN.
- La API Python acepta velocidad por estacion de salida. El dialogo aplica velocidad constante. El ajuste robusto de hiperbolas, la separacion de eventos planos y la prediccion lateral sobre batimetria suministrada son diagnosticos en echodzpro/seismic_diagnostics.py. El residuo puede contener ruido y reflexiones. La prediccion lateral supone dispersion puntual y exige referencia vertical conocida. Quedan pendientes controles graficos para esos diagnosticos, el modelo espacial editable y la validacion geofisica de campo. La matriz conserva estado parcial.
- El escaneo se puede cancelar. La evaluacion normal de la capa es sincrona y puede tardar en aperturas grandes.

## Comparacion reproducible

Windows, MATLAB R2026a, funciones originales de SonarDZPRO v3.122. Ejecutar tests/reference_migration.m en directorio temporal con la referencia en el path y samples.mat aportado localmente. Definir ECHODZPRO_MIGRATION_REFERENCE apuntando al directorio y ejecutar pytest tests/test_migration_reference.py. No se distribuyen adquisiciones.

Se usaron las primeras 512 muestras de 48 trazas Dickson a 8000 Hz, con geometria de ensayo, sin inferir una velocidad ni una trayectoria del lago. Seis casos de migrationCore313 con aperturas fijas y adaptativas, huecos, estaciones duplicadas, segmentos, modelos de tiempo, antialias y velocidad espacial coincidieron muestra por muestra y en las mascaras. La diferencia inicial de 0.00048828125 en seismicDiffractionStackExperimental desaparecio al posponer la conversion a float32. Los cuatro resultados de diffSeparate355 coincidieron exactamente, incluyendo el soporte y la mascara. Las pruebas propias de MATLAB de migracion, hiperbolas, separacion y reflexiones laterales finalizaron correctamente. En Python se contrastaron el enfoque sintetico, ajuste de apice, soporte comun, reconstruccion, pendiente batimetrica y discontinuidades, independencia de ventanas, recorte y reversibilidad.

Regresion en Windows con referencias locales: 784 pruebas superadas, arranque grafico correcto y otras 19 pruebas con Qt nativo superadas.
