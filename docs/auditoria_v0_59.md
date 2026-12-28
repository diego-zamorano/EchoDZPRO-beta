# Auditoría 2D v0.59 — en curso

## Alcance

Revisión conjunta de Traditional, ClearVu, SideVu, sísmica, GPR y radar aéreo antes de solicitar la aceptación 2D y avanzar al visor 3D. La aprobación posterior del usuario incorporó GPR y radar aéreo al alcance; la exclusión de radar en documentos anteriores es histórica.

## Ejecución actual

En Windows con Python 3.13.5 y Qt nativo, las pruebas focalizadas actuales de fuentes reales, GPS ReflexW, radar aéreo ReflexW, exportación aérea y exportación GPR aprobaron 31 casos. Esta ejecución no sustituye la regresión acumulada ni la validación final de una distribución v0.59.

Los cotejos actuales de RSD y Dickson contra las referencias locales aprobaron otros 10 casos. Los ZIP finales de v0.49 a v0.58 coinciden con sus manifiestos SHA-256. Las pruebas de arranque de una compilación no equivalen a la aceptación de la candidata en un equipo limpio.

Después de empaquetar la candidata se verificó también la exportación y relectura NPZ de tres trazas reordenadas del T14 procesado. Las cabeceras, retardos e identificadores coincidieron con las trazas de entrada y el SHA-256 del archivo de adquisición permaneció sin cambios. La prueba verifica trazabilidad, no el significado físico de los retardos.

La revisión posterior detectó una cabecera SEG-Y propia que podía pasar por externa al dañarse, una lectura de metadatos extendidos mayor que el límite por bloque y una carrera durante el guardado de proyectos. Se corrigieron en desarrollo y pasaron 83 pruebas focalizadas en Windows. En un AD1 local de 104 MB, dos guardados medidos tomaron 0,745 y 0,713 s antes de la revalidación adicional, y 0,870 y 0,893 s después. Esta medición no predice rendimiento en otros equipos o archivos.

## Aspectos que requieren interpretación prudente

- SideVu de tres bytes conserva la vista histórica de 16 bits. La interpretación física completa de los tres bytes no está validada.
- La correspondencia física traza a traza entre algunos BIN y CSV aéreos no cuenta con una referencia independiente. La selección explícita de un CSV no prueba esa correspondencia.
- Los retardos individuales de los productos ReflexW procesados se conservan sin aplicar. El significado físico del relleno aún requiere verificación.
- La posición real de la superficie, la elevación estimada y la referencia vertical de la campaña aérea requieren validación independiente. Los ejemplos de superficie usados en las pruebas son sintéticos.
- La vista superficial usa vecino más próximo para representar amplitudes y no cambia la matriz de origen. Los filtros espaciales y las deconvoluciones aéreas no están habilitados en v0.58.
- Los resultados de Smart Picking y filtros frente a datos o referencias concretas no demuestran paridad general ni interpretación geológica.

La regresión acumulada de v0.59 aprobó 1110 pruebas. La nueva copia fija v0.59.1 RC2, con las correcciones de SEG-Y y guardado, aprobó 1114 pruebas en 283.45 s en Windows, Python 3.13.5 y Qt nativo. Su compilación y demostración extraída superaron las pruebas de arranque. La candidata no ha sido validada en un equipo limpio distinto ni aceptada por el usuario. No avanzar al visor 3D antes de esa aceptación.

La comparación de la candidata extraída con su código fuente produjo resúmenes idénticos para tres RSD y un TXT de Dickson, conservando los SHA-256 de los cuatro archivos de adquisición.

## v0.59.2 RC3

- El guardado rechaza un destino que apunta a una cabecera ReflexW mediante un enlace simbólico o comparte su identidad mediante un enlace duro. Comprueba el destino de nuevo antes del reemplazo final.
- La reapertura vuelve a localizar las cabeceras ReflexW y verifica sus SHA-256 después de decodificar todos los perfiles. Esto detecta cambios en la cabecera de un perfil ya leído mientras se carga otro.
- El guardado resuelve el directorio de destino antes de calcular las rutas relativas, crear el archivo temporal y reemplazar el manifiesto. Sigue rechazando un enlace simbólico en el nombre final del proyecto.

Las pruebas focalizadas de proyectos, sísmica extendida y radar ReflexW dieron 75 aprobadas y 4 omitidas en Windows con Python 3.13.5. Las cuatro omitidas requieren grabaciones aéreas de referencia. Una ejecución de `tests/test_radar_reflex_056.py` con los datos reales de Cipreses aprobó sus 8 pruebas.

La regresión acumulada final de RC3 dio 1070 aprobadas y 48 omitidas en 115,49 s. Las omisiones corresponden a datos o referencias que no se configuraron para esa ejecución; las 8 pruebas de radar ReflexW de Cipreses se ejecutaron por separado con datos reales y aprobaron. La compilación Windows pasó el arranque gráfico y la demostración sintética. Queda pendiente la prueba y aceptación en un equipo Windows limpio distinto.

## v0.59.3 RC4 — mejoras solicitadas durante la prueba

En las primeras 2001 trazas del perfil de Dickson identificado por la huella interna del picking manual, con pasabanda 100–700 Hz y 20 % de coseno, se comparó el seguimiento contra ese picking. Con dos anclas el error mediano pasó de 1,788 a 0,229 ms; con tres, de 1,063 a 0,178 ms. El salto máximo entre trazas pasó de 0,461 a 0,237 ms/traza con dos anclas y de 0,531 a 0,242 ms/traza con tres. Las anclas se conservan y el suavizado se separa en huecos sin datos. Esto no demuestra equivalencia general con MATLAB ni precisión en otras campañas.

El TXT y el `.epick` conservaron sus SHA-256. La identidad interna del `.epick` corresponde al perfil de la captura, aunque el nombre del `.epick` indica otro tramo.

En un cálculo de cuadros del perfil Dickson con ese mismo pasabanda, la mediana de ocho desplazamientos de una traza pasó de 387 a 27 ms con rejilla estable y caché acotada de 64 MiB. Es una medición local del cálculo en Python, no de FPS de la interfaz ni una garantía para otros equipos.

La regresión final en Windows con Python 3.13.5 y Qt nativo dio 1078 aprobadas y 49 omitidas por no configurar fuentes o referencias en esa ejecución. La comparación del picking manual y el cotejo con referencias locales se ejecutaron aparte: 12 pruebas focales aprobadas. El cálculo Smart de sísmica y radar se realiza en segundo plano con progreso indeterminado; RSD conserva el cálculo al marcar anclas. Se mantiene pendiente la aceptación de la candidata en otro equipo.

El recuadro Y/X Ratio estima la exageración vertical mediante las escalas físicas visibles, la navegación y la conversión de tiempo a profundidad configuradas. Es una estimación media para la ventana visible; la escala puede variar a lo largo del perfil. Muestra N/A si faltan datos o un modelo válido, incluido SideVu con alcance oblicuo y radar aéreo sin un modelo de velocidad para toda la sección.

Tras incorporar Y/X Ratio, la regresión completa dio 1081 aprobadas y 49 omitidas en 118,70 s, con 36 advertencias no detalladas en esa ejecución. Las tres pruebas específicas de Y/X Ratio se repitieron con advertencias habilitadas y aprobaron sin advertencias.

## v0.59.4 RC5 — interfaz, distancia GPS y corte

La interfaz se reorganizó siguiendo la referencia del usuario. El eje en metros utiliza la separación acumulada derivada de navegación para la visualización; las amplitudes y claves de traza originales no se remuestrean como producto científico. Los GPS repetidos se distribuyen de forma interpolada entre posiciones distintas y se advierte en la interfaz. Las trazas finales de igual posición pueden inspeccionarse individualmente en Trace Number.

Los huecos GPS internos aparecen en blanco, incluso cuando ocupan menos de un píxel; la distancia directa entre sus extremos es solamente una cota inferior, no una trayectoria medida. Si faltan extremos o no hay una separación suficiente, no se ofrece esa geometría. No se utiliza la separación estimada de huecos como distancia científica en mediciones o Y/X Ratio. SideVu conserva el alcance oblicuo horizontal.

Cut y Merge comparten diálogo. Cut permite seleccionar divisiones en mapa o por índice, conservar un intervalo con deshacer y exportar segmentos TXT originales o SEG-Y originales/filtrados con sus pickings. En una comprobación local con 64 trazas de Dickson se releyeron tres segmentos de cada formato, con sus amplitudes y cuatro picks, sin cambiar el hash del original. La prueba no demuestra equivalencia general de todos los formatos y campañas.

Tras el ajuste para mantener visibles los huecos GPS subpíxel, la regresión general de Windows con Python 3.13.5 y Qt nativo finalizó con 1097 pruebas aprobadas, 49 omitidas y 36 advertencias en 127,03 s. Las omisiones corresponden a fuentes o referencias no configuradas para esa ejecución; las pruebas focales con datos reales indicadas se ejecutaron por separado. Sigue pendiente la prueba de la distribución en otro equipo y la aceptación del usuario.

## v0.59.5 RC6 — unión de intervalos y herramientas

Cut y Merge permiten seleccionar intervalos en el mapa; Merge admite ordenar tramos y agrega trazas silenciadas sin GPS en los huecos. La separación GPS típica estimada se muestra y puede ajustarse; la longitud directa entre extremos no demuestra el recorrido real. Los SEG-Y compuestos se acompañan de `.merge.json` con la procedencia de las trazas e intervalos. El programa rechaza mezclar CRS confirmado y desconocido y omite elevaciones sin referencia vertical común.

Con dos TXT reales de Dickson se exportaron y releyeron 128 trazas originales y 1933 silenciadas, con separación estimada de 0,558 m y distancia directa de 1079,291 m. Los SHA-256 de ambos archivos originales se conservaron. Esta es una prueba localizada, no una validación de todas las adquisiciones.

Waypoint reúne POI y marcadores, sin descartar anotaciones guardadas. Se incorporaron controles de mapa, confirmación al cambiar de perfil desde el mapa, resaltado de herramientas y un umbral de pulsación para desplazar el perfil mientras se interpreta.

La regresión general final en Windows, Python 3.13.5 y Qt nativo dio 1103 aprobadas, 49 omitidas y 36 advertencias en 115,88 s. Las referencias o fuentes omitidas no estaban configuradas para esa ejecución; se efectuaron por separado pruebas focales con Dickson real. Sigue pendiente la aceptación del usuario y la prueba de esta distribución en otro equipo.

## v0.59.6 RC7 — icono y arranque Windows

Se incorpora el icono de ondas acústicas elegido por el usuario en el ejecutable, la ventana y la barra de tareas. `EchoDZPRO.exe` es gráfico y no abre consola; `EchoDZPRO-CLI.exe` conserva comandos y pruebas de diagnóstico. En una compilación preliminar se comprobó el subsistema gráfico de Windows del primero, el subsistema de consola del segundo y la presencia de recursos de icono en ambos.

En la compilación final se repitieron las comprobaciones de subsistema e iconos. El ejecutable gráfico pasó apertura y cierre automático; la demostración con el CLI pasó sus comprobaciones. La regresión general dio 1103 aprobadas, 49 omitidas y 36 advertencias en 119,32 s. La presentación de la barra de tareas y el arranque en otro computador aún requieren comprobación del usuario.

## v0.59.7 RC8 — importación de varios RSD

Las importaciones múltiples, la adición de grabaciones y la reapertura de proyectos usan automáticamente almacenamiento temporal en disco si no se ha configurado otro directorio. Los arreglos científicos mantienen sus muestras y máscaras completas. Antes de decodificar cada RSD se comprueba el espacio libre estimado más una reserva; si es insuficiente se rechaza la operación sin publicar una sesión parcial. Los archivos temporales se liberan al cerrar sus referencias o terminar el proceso.

En Windows se abrieron conjuntamente los ocho RSD de Sonar_Recordings, con 23 canales. Las matrices de amplitud y validez usaron archivos temporales mapeados en lugar de memoria del heap; esa cifra no mide la memoria de todo el proceso ni las páginas de caché del sistema. La importación tomó 44,8 s en una ejecución local. Se verificaron los SHA-256 originales antes y después y se probó la selección y visualización de canales en la interfaz.

El selector presenta Traditional, ClearVu y SideVu en ese orden, sin cambiar el orden de almacenamiento ni la identidad de los canales; se prioriza Traditional en grabaciones recién abiertas y se conserva la selección al reabrir proyectos. El indicador Y/X permite solicitar una exageración y ajusta la vista sin modificar datos; si la geometría o los límites impiden el valor, informa el resultado disponible.

La regresión final en Windows con Python 3.13.5 y Qt nativo dio 1105 pruebas aprobadas, 49 omitidas y 36 advertencias en 123,53 s. Las omisiones corresponden a fuentes o referencias no configuradas en la ejecución general; la prueba de los ocho RSD se ejecutó aparte. Queda pendiente verificar el paquete en otro computador.

## v0.59.8 RC9 — apertura GPR Cipreses A1

El TXT A1 verificado se reconoce por tamaño y SHA-256, no por nombre. Se abre con 1024 muestras y 12,5 ns a partir de la configuración de campaña documentada en el informe, sin preguntar en modo de importación normal. El lector verifica de nuevo la identidad al terminar, antes de publicar el perfil. La cantidad de palabras puede contarse en las trazas; el intervalo de 12,5 ns no figura como campo en el TXT inspeccionado y procede del muestreo de 80 MHz del informe. Otros archivos GPR no identificados requieren confirmar el intervalo; una longitud de 1024 no lo determina. Las muestras parciales conservan su máscara NoData.

En Windows aprobaron 30 pruebas focales con el TXT real y la referencia local, incluida la apertura sin diálogo, la identidad ante cambios y el caso desconocido sin intervalo supuesto. La ruta avanzada permite introducir manualmente la configuración.

En archivos no identificados, el diálogo acepta intervalo en ns o frecuencia de muestreo en MHz y sincroniza ambos valores mediante `intervalo_ns = 1000 / frecuencia_MHz`. Se comprobó la equivalencia de 80 MHz con 12,5 ns y de 400 MHz con 2,5 ns, además de entradas inválidas.

La regresión general de Windows, Python 3.13.5 y Qt nativo dio 1107 aprobadas, 49 omitidas y 36 advertencias en 140,94 s. Las omisiones corresponden a fuentes o referencias no configuradas en esa ejecución; los 30 casos focales con Cipreses y la referencia local se ejecutaron aparte. La aceptación en otro equipo sigue pendiente.

## v0.59.9 RC10 — radar y herramientas de interpretación

La apertura GPR muestra y permite modificar la configuración reconocida antes de importar. El radar muestra distancia equivalente con velocidad inicial de hielo frío de 0,168 m/ns, editable; se rotula el origen temporal y no se presenta como profundidad calibrada si no se ha establecido el tiempo cero. La velocidad varía con las condiciones del medio. Fuente: https://www.cambridge.org/core/journals/annals-of-glaciology/article/continuous-profiles-of-electromagnetic-wave-velocity-and-water-content-in-glaciers-an-example-from-bench-glacier-alaska-usa/82DA3E6BB4AD78B080505FCF7348BD07

En el picking manual GPR de Cipreses, cuya huella corresponde al TXT, se cotejaron 626 trazas sin filtros. Con tres anclas, el seguimiento pasó de 259 a 625 trazas y el error mediano frente al picking manual de 130,50 a 7,97 ns; el P90 fue 17,82 ns. Con dos anclas cubrió 624 trazas, con mediana 9,53 ns y máximo 224,09 ns. Hay sensibilidad a la ubicación y número de anclas; esta prueba no demuestra precisión general y el usuario debe revisar el resultado. Se mantienen anclas, máscaras y discontinuidades. Los SHA-256 del TXT y del picking de referencia no cambiaron.

Los waypoints muestran un punto circular y admiten exportar KMZ, GPX o Shapefile en ZIP. Se simplifican menús por modalidad, se indica el bloqueo de horizontes y se propone el nombre de archivo y número de picking al guardar.

## v0.59.10 RC11 — procesamiento y exportación radar

Los filtros equivalentes comparten kernels con sísmica y convierten las unidades radar. El alcance puede ser archivo actual, todos los compatibles o selección; se valida antes de publicar el grupo y los ajustes sucesivos sustituyen la capa creada por ese diálogo. Las ganancias incluyen Energy Decay. Once operadores 2D están disponibles para GPR terrestre; radar aéreo no dispone de esa malla 2D. La migración GPR requiere velocidad, tiempo cero y geometría explícitos; no se ofrece para radar aéreo sin modelo de aire y superficie.

Brillo y contraste son interactivos, con doble clic para neutralizar cada ajuste y contraste automático activado por defecto. Las capas permiten exportación según la representabilidad del formato elegido. SEG-Y radar usa los campos extendidos Rev. 2.1: 12,5 ns se almacena como 0,0125 microsegundos. La máscara NoData, CRS y ciertos metadatos se preservan mediante una extensión privada; otro lector puede interpretar NoData como ceros y no recuperar el CRS. No se comprobó la apertura en lectores de terceros.

En Windows se exportaron y releyeron perfiles reales de Cipreses terrestre y aéreo (12,5 y 2,5 ns) preservando amplitudes, eje, máscara y metadatos relevantes; sus hashes no cambiaron. Las cabeceras fueron inspeccionadas independientemente con struct. La referencia manual GPR y sus limitaciones se documentan en RC10. Las 157 pruebas focales del catálogo y 40 de exportación aprobaron.

La regresión general en Windows con Python 3.13.5 y Qt nativo finalizó con 1185 aprobadas, 50 omitidas y 36 advertencias. Las omisiones requieren datos o referencias no configuradas en esa ejecución; las pruebas focales arriba indicadas se ejecutaron por separado. La aceptación de esta versión en otro equipo sigue pendiente.

## v0.59.11 RC12 — RSD, espectro y migración

Traditional, ClearVu y SideVu disponen de media y mediana de muestras nativas por ping, con NaN separado y sin operar entre rangos distintos. Ganancia y desplazamiento existentes operan en cuentas de intensidad, no en frecuencia acústica calibrada. SideVu conserva la advertencia de lectura provisional de muestras de 3 bytes. En el RSD real 12MAR24-1523-01, vistas reducidas de 128 × 256 tardaron aproximadamente 0,05–0,06 s por canal y SideVu combinado 0,09 s con mediana; no son mediciones de perfil completo. SHA-256 original sin cambios. El render es síncrono, sin cancelación; se recomienda una arquitectura de worker y mediciones adicionales antes de optimizar.

View / Frequency Spectrum estima densidad espectral media Welch con ventanas Hann, solapamiento del 50 %, media retirada y ventanas incompletas excluidas. Admite perfil completo, vista y selección, en Hz para sísmica y MHz para radar, con potencia por Hz. RSD no dispone de señales acústicas temporales decodificadas. El espectro del procesamiento de migración visible se rechaza por coste y cancelación; se puede analizar Original o una capa exportada y reabierta. Ocho pruebas focales incluyen sinusoides, NoData, filtros, ROI y cancelación; se probaron 200 trazas del GPR real de Cipreses sin cambiar el original.

Kirchhoff sísmico se probó con objetivos sintéticos, offsets cero, absoluto y relativo, y antialias activado/desactivado; se corrigió el cruce de huecos GPS al usar separación nominal. Un tramo real de Dickson se procesó sin cambiar su SHA-256, sin validar geológicamente el resultado. La migración GPR usa suma de difracción, no Kirchhoff; radar aéreo no ofrece migración. La selección del significado de Load automatic picking está pendiente de confirmación.

La suite general en Windows, Python 3.13.5 y Qt nativo terminó con 1211 aprobadas, 50 omitidas y 36 advertencias en 127,83 s. Las referencias omitidas no se cuentan como verificadas; los casos reales indicados se ejecutaron aparte.

## v0.59.12 RC13 — Kirchhoff para GPR

Processing / Migration ofrece GPR Kirchhoff migration con velocidad electromagnética constante, geometría localmente plana, separación de antenas, tiempo cero, apertura, ángulo y antialias. Usa semiderivada temporal normalizada, ponderaciones por celda, oblicuidad, apertura y rango. Las amplitudes se normalizan; no son reflectividad calibrada ni una solución electromagnética vectorial completa. La implementación y sus límites son explícitos, y se mantiene la suma de difracción independiente.

La suite focal de migración terminó con 36 pruebas aprobadas: offset cero y no nulo, unidades, NoData, huecos, antialias, cancelación, receta y ventana gráfica. Se procesaron 64 trazas del GPR real de Cipreses con 0,168 m/ns y separación nominal de 0,5 m usada como prueba, sin modificar el SHA-256 del archivo; esos valores no validan la geometría real ni la interpretación geológica. El alcance no incluye radar aéreo ni relieve o velocidad variables.

La regresión general en Windows con Python 3.13.5 y Qt nativo terminó con 1220 pruebas aprobadas, 50 omitidas y 36 advertencias en 125,58 s. Las omisiones no se consideran aprobadas; las pruebas focales indicadas se ejecutaron aparte.

## v0.59.13 RC14 — esquema de antenas y recorte vertical

Info de Kirchhoff GPR incluye un esquema interactivo de transmisor, receptor y reflector, comparando separación nula y la ingresada para un reflector hipotético a un metro. Muestra tiempos de propagación para la velocidad elegida, sin retardo instrumental; la geometría no está a escala. El texto advierte sobre tiempo cero y recortes verticales.

La migración GPR toma el origen del eje instrumental retenido menos el retardo configurado. Una prueba sintética con recorte a 40 ns y retardo de 30 ns enfocó el mismo punto que la señal completa; cortar muestras puede modificar amplitudes y efectos de borde. Si el recorte externo reinicia el eje y no conserva su desplazamiento, no puede inferirse el tiempo original. Radar aéreo no dispone de migración; su geometría y retardos por traza necesitan tratamiento específico.

La regresión general en Windows con Python 3.13.5 y Qt nativo dio 1221 aprobadas, 50 omitidas y 36 advertencias. Después del ajuste visual final y la incorporación de la prueba de recorte se ejecutaron 116 pruebas focales aprobadas de Info y migración. Las omisiones no se consideran aprobadas.

## v0.59.14 RC15 — migración aérea de dos medios

Se incorpora una migración de suma de difracciones para radar aéreo con trayectorias refractadas aire-hielo mediante Fermat, picking de superficie congelado por traza, velocidad homogénea, altura constante y superficie horizontal; no es una migración topográfica completa ni ofrece amplitud calibrada. El usuario confirma altura y referencia temporal, incluido cualquier recorte. Se requiere un horizonte de superficie compatible; sin superficie no se inventa. Top Mute no corrige tiempo cero. La receta preserva identidad, tiempos y huella de navegación; cancelación sin publicar cambios, límites explícitos de trabajo, y exportación con vecindad completa.

Los delay ReflexW no nulos o desconocidos bloquean la migración hasta verificar semántica. El historial de T08 .99 y T14 .10 registra static correction; T14 .12 registra después Kirchhoff migration. La documentación ReflexW señala que una corrección estática puede tener diversas causas y no siempre actualiza la cabecera. Delay frente a elevación dio r=0,296 para T08 y r=0,429 para T14, sin validar datum; no acredita una corrección topográfica. T14 .10 y .12 son posibles referencias de auditoría, pero sin parámetros y superficie confirmados no se afirma paridad. Fuentes: https://www.sandmeier-geo.de/Download/gpr_2d_import_processing.pdf y https://www.sandmeier-geo.de/Download/reflexw_manual_a4_booklet.pdf

Pruebas sintéticas contrastan trayectorias con minimización independiente, superficie/NoData, cancelación y recorte con eje conservado. En T08 .00T real, 4045 × 790, 0,168 m/ns, altura 15 m y espaciamiento 0,5 m son supuestos de prueba, no calibración; apertura ±2 m tomó 5,51 s y 24,8 MiB de asignaciones adicionales rastreadas. Archivo original conservado por hash. No se considera validación geológica del resultado.

Regresión general en Windows con Python 3.13.5 y Qt nativo: 1233 aprobadas, 50 omitidas y 36 advertencias en 118,75 s. Se repitieron 11 pruebas focales después de los últimos ajustes del diálogo. Las pruebas omitidas no se consideran aprobadas; falta aceptación y validación de campo independiente.

## v0.59.15 RC16 — cargar fondo registrado RSD

Picking Settings / Load automatic picking carga en P1 las profundidades que la sonda registró en Traditional o ClearVu; no calcula una detección nueva. Los valores sin rango o muestras válidas se omiten y los puntos existentes no se reemplazan. La procedencia es IMPORTED, se puede editar, guardar en .epick y deshacer la carga. SideVu no permite picking; P1 debe estar seleccionado, visible y desbloqueado.

En LV06.RSD se cargaron 2545/2545 valores Traditional y 2531/2531 ClearVu; SHA-256 original intacto. Esto verifica lectura, no exactitud batimétrica. Las pruebas de dominio incluyen máscara, identidad, conservación de interpretaciones y persistencia .epick; la prueba Qt verifica cargar, editar y deshacer.

La regresión general en Windows con Python 3.13.5 y Qt nativo terminó con 1238 aprobadas, 50 omitidas y 36 advertencias en 141,90 s. Las pruebas omitidas no se consideran aprobadas.

## v0.59.16 RC17 — icono de Picking Settings

El botón de ajustes de picking usa un engranaje, comprobado visualmente mediante Qt. La función y los demás iconos no cambian.

La regresión general en Windows con Python 3.13.5 y Qt nativo terminó con 1238 aprobadas, 50 omitidas y 36 advertencias en 123 s. Las omisiones no se consideran aprobadas.

## v0.59.17 RC18 — SideVu, exportación y medición A–B

SideVu muestra Y/X cuando existe distancia recorrida calibrada y escala de alcance oblicuo; el alcance no es distancia horizontal corregida. Permite ajustar la relación por clic. Se probó un RSD real de 18.605 filas y 2922,40 m de distancia sin alterar su hash, además de casos de vista combinada, huecos y ajuste de 1×.

La exportación SideVu reúne producto, ambos lados por defecto, resolución y referencia de fondo en una ventana antes de elegir archivo. Se conservan productos GPS e interpretaciones y la elección de un solo lado. La salida de imagen y planta usa amplitudes originales, sin filtros; el PNG puede ser una vista reducida, y ambos hechos se indican. La proyección métrica se calcula automáticamente cuando el CRS fuente es conocido; si no, se selecciona un sistema por nombre. Se exportaron KMZ y PNG con 100 pings por lado de un RSD real, verificados con lectura y hash original sin cambios.

La interfaz no solicita códigos EPSG: los sistemas de coordenadas se seleccionan por nombre. A–B permite mediciones consecutivas, etiquetas centradas/acotadas, arrastre de extremos y goma, conservándolas al cambiar de perfil durante la sesión. Las mediciones no se guardan en .echo y su borrado no está integrado con deshacer; no confundir con anotaciones persistidas.

La regresión general en Windows con Python 3.13.5 y Qt nativo terminó con 1251 aprobadas, 50 omitidas y 36 advertencias en 149,77 s. Las omisiones no se consideran aprobadas. La prueba real focal SideVu se ejecutó separadamente.

## v0.59.18 RC19 — captura mejorada SideVu

Una herramienta visible solo en SideVu captura una copia del frame y del rango visible, muestra comparación y permite ajustar reducción de ruido y contraste local antes de guardar PNG. No aplica capas ni altera adquisición; PNG conserva ejes y metadatos de origen, vista, reducción y parámetros, pero no incluye anotaciones. La vista puede estar reducida y la decodificación SideVu de tres bytes sigue siendo provisional.

El método local determinista combina media bilateral y contraste limitado al rango del vecindario, preservando NaN y separando babor/estribor; no utiliza IA generativa ni añade resolución. Puede suavizar o enfatizar detalles y no garantiza fidelidad geológica. Se verificaron identidad con controles en cero, límites, separación, máscaras, cancelación y cierre. En RSD real 12MAR24-1523-01 una ventana 301 × 1024 tardó 0,43 s, sin cambio de hash; esta observación no valida la interpretación.

Regresión general en Windows con Python 3.13.5 y Qt nativo: 1260 aprobadas, 50 omitidas y 36 advertencias en 153,20 s. Tras corregir el redimensionamiento se ejecutaron 9 pruebas focales adicionales, todas aprobadas. Las omisiones no se consideran aprobadas.


## v0.59.19 RC20 — contraste de ventana y captura SideVu

Palette permite adaptar el contraste a la ventana visible; en SideVu está activado inicialmente y el umbral de sombras comienza en 5 %, ajustable entre 0 y 25 %. Los valores inferiores se representan con el color mínimo sin alterar amplitudes. El ajuste se actualiza después del desplazamiento y antes de capturar; en otros modos es opcional.

La captura usa reducción bilateral y contraste local limitado por los valores originales vecinos, con canales separados y NaN conservados. No emplea IA generativa ni garantiza fidelidad geológica. En el RSD 12MAR24-1523-01, filas 2100–2300, se compararon las vistas usando 20 % de umbral visual; el hash del archivo permaneció idéntico. Es una muestra ilustrativa, no una validación científica ni una equivalencia con el ejemplo de IA. La decodificación SideVu de tres bytes sigue provisional.

Regresión general en Windows con Python 3.13.5 y Qt nativo: 1265 aprobadas, 50 omitidas y 36 advertencias en 147,89 s. Las omisiones no se consideran aprobadas. Se corrigió un temporizador activo durante el cierre detectado en la primera ejecución y se añadió una prueba específica. El ejecutable reconstruido superó la prueba de arranque.


## v0.59.20 RC21 — relación inicial RSD

Al abrir una vista RSD sin vista previa guardada se intenta establecer Y/X en 2×, usando distancias disponibles y los límites del perfil. Si falta calibración se conserva la vista y el indicador N/A; no se inventan distancias. Las vistas guardadas prevalecen y otras modalidades no cambian. Alcanzar 2× depende de los límites de la geometría.

Regresión Windows, Python 3.13.5 y Qt nativo: 1267 aprobadas, 50 omitidas y 36 advertencias en 143,06 s; las omisiones no se consideran aprobadas. La primera ejecución reveló dos pruebas de medición con puntos fuera de la nueva vista inicial; se preparó la vista completa en esas pruebas y se repitió la suite. El ejecutable y la demostración superaron sus comprobaciones de arranque.


## v0.59.21 RC22 — captura y rango por selección

Palette permite seleccionar un rectángulo de SideVu; el mínimo y máximo finitos de la vista renderizada definen extremos de paleta y desactivan contraste automático. Las amplitudes fuera del rango se representan en colores extremos, sin modificar datos. La selección usa muestras de la vista, que pueden ser de resolución reducida. Esc cancela.

El PNG mejorado se dibuja con al menos el ancho en píxeles de la captura principal, manteniendo la relación del panel; la mayor salida no añade resolución acústica y el frame de entrada puede estar reducido. Se incluye tamaño y forma de entrada en metadatos. El algoritmo de mejora no es IA, no representa una nueva adquisición y no se ha validado un modelo generativo para sonar.

Regresión Windows, Python 3.13.5 y Qt nativo: 1268 aprobadas, 50 omitidas y 36 advertencias en 155,93 s. Las omisiones no son aprobaciones. La selección rectangular y dimensiones de exportación se verificaron en GUI; el ejecutable superó la prueba de arranque. La investigación de modelos no constituye implementación ni validación de IA.


## v0.59.22 RC23 — bloqueo de paleta

Block Palette congela LUT, niveles, brillo y contraste, deshabilita los controles correspondientes y detiene los ajustes automáticos mientras está activo, incluso durante navegación, procesamiento o cambio de perfil. Unblock Palette restaura el acceso a los controles; el contraste de ventana vuelve a calcularse si está habilitado para el perfil. El bloqueo solo afecta a la presentación durante la sesión y no modifica datos.

Regresión Windows, Python 3.13.5 y Qt nativo: 1269 aprobadas, 50 omitidas y 36 advertencias en 154,75 s. Las omisiones no se consideran aprobaciones. La prueba específica cubre navegación, aplicación de filtro y cambio de perfil con bloqueo activo. El ejecutable superó la prueba de arranque.


## v0.59.23 RC24 — SideVu IA experimental y escala

La captura permite filtros locales y modelos Real-ESRGAN o Real-ESRNet x4 mediante NCNN/Vulkan local, una o dos pasadas, mezcla ajustable, separación de canales y máscara NaN. Los modelos se entrenaron para imágenes generales, no para sonar; los detalles inferidos no son mediciones, pueden ocultar o inventar rasgos, y no equivalen a una adquisición de frecuencia mayor. Se usa representación de intensidad de 8 bits limitada por la paleta visible. El proceso admite cancelación y no cambia los datos originales. Hasta un millón de píxeles de entrada; no se garantiza disponibilidad de Vulkan en otros equipos.

En 12MAR24-1523-01 se probaron modelos con datos reales del sector del objeto; en GTX 1660 Ti la imagen 240 × 1600 tardó 12–13 s por modelo, a 4× y una pasada. Una segunda pasada sobre captura incrementó textura inventada. Son comparaciones visuales sin referencia física de resolución alta; no demuestran superioridad científica. El algoritmo local previo sigue disponible. El PNG incluye metadatos de método y pasadas.

Se corrigió el ajuste inicial 2× al recibir la calibración GPS, manteniendo vistas guardadas y la navegación manual. Las etiquetas A–B muestran un decimal en metros. La distribución coloca los archivos auxiliares en subcarpetas.

Palette presenta candado, selección rectangular y restablecimiento como iconos; el restablecimiento devuelve paleta y ajustes visuales por defecto de la modalidad. El modelo admite ventanas pequeñas mediante ampliación de bordes para inferencia y recorte posterior. Prueba local desde GUI con Real-ESRGAN completada en la GPU.

Regresión Windows con Qt nativo: 1273 aprobadas, 50 omitidas y 36 advertencias en 151,51 s; las omisiones no son aprobaciones. Las pruebas posteriores específicas de escala y navegación dieron 15 aprobadas. El modelo Real-ESRGAN real fue ejecutado desde la GUI y en el tramo SideVu. En el archivo real, tras ajuste inicial se midieron 1,96× Traditional/ClearVu y 2,00× SideVu; persiste una diferencia de alrededor de 2 % en los primeros. Se comprobó arranque y demostración con el ejecutable y CLI alojado en subcarpeta.

La captura mejorada exporta el mismo encuadre y las mismas dimensiones en píxeles que la captura principal, conserva ejes y restaura el indicador Y/X. Se verificó con el RSD real y se guardó una imagen de 1657 × 884 de las filas 2050–2350. La capa mejorada puede cubrir anotaciones sobre el perfil.

Tras la corrección de encuadre, regresión completa repetida: 1273 aprobadas, 50 omitidas y 36 advertencias en 150,55 s. Se repitieron las pruebas de arranque y demostración del paquete reordenado.


## v0.59.24 RC25 — IA generativa opcional en línea

La captura SideVu ofrece FLUX.2 klein 4B de Cloudflare Workers AI mediante cuenta y token del usuario. El envío solo ocurre al pulsar Generate online; se manda el área visible como PNG con lado máximo 511 píxeles, sin ejes ni nombre de archivo. Las credenciales no se guardan; el usuario debe usar el plan Workers Free para evitar cargos y puede agotar la cuota diaria. La cuota y condiciones dependen del proveedor. La salida se presenta como ilustración no georreferenciada, puede modificar geometrías, no reemplaza datos y lleva marca en la exportación.

Se verificaron preparación de imagen, petición simulada, cancelación, fallo y marca de agua; no se probó una llamada real de Cloudflare por falta de cuenta y token en el entorno. No se afirma que su calidad iguale a ChatGPT ni que esté validada para sonar.

Regresión Windows con Python 3.13.5 y Qt nativo: 1277 aprobadas, 50 omitidas y 36 advertencias en 150,84 s. Las omisiones no son aprobaciones. El ejecutable y la demostración de la distribución reordenada superaron sus pruebas de arranque. La integración Cloudflare solo tiene pruebas simuladas; no se disponía de credenciales para realizar una petición real.


## v0.59.25 RC26 — selector y credenciales de IA en línea

AI Online aparece en Method y vuelve al método local anterior al cerrar su ventana. La cuenta y el token se cifran con Windows DPAPI al iniciar una solicitud y se guardan transaccionalmente en LOCALAPPDATA/EchoDZPRO/<versión>/cloudflare.dat; no se incluyen en proyectos ni entregas y solo se descifran con el usuario de Windows correspondiente. Cada versión tiene almacenamiento independiente. Si falla el cifrado o guardado, no se realiza el envío. La conexión real a Cloudflare sigue sin probarse por falta de credenciales; las pruebas de red son simuladas.

Regresión Windows con Python 3.13.5 y Qt nativo: 1279 aprobadas, 50 omitidas y 36 advertencias en 168,27 s. La prueba adicional de fallo de guardado cifrado también pasó. Se probó DPAPI con credenciales ficticias y lectura en un proceso nuevo, y el selector al abrir y cerrar repetidamente. El ejecutable y demostración arrancaron. La conexión Cloudflare real no se ha validado.


## v0.59.26 RC27 — Smart Picking RSD y arrastrar archivos

Smart Picking puede usar el fondo registrado de la sonda como guía cuando todas las anclas están a no más de 0,20 m y de 0,4 veces el corredor, con cobertura suficiente. Se atenúan valores atípicos y valores sin soporte vuelven a la guía manual. Los metadatos no se copian como picks; se mantienen las anclas y huecos sin eco. Puede seguir un reflector equivocado si la sonda se equivoca suavemente entre anclas: revisar siempre el resultado.

En 12MAR24-1523-01.RSD, ClearVu trazas 8000–8400: cobertura 55,9 %, mediana de diferencia con fondo registrado 0,068 m y percentil 90 0,259 m. La sonda no es verdad independiente; en 177 trazas del tramo las muestras cercanas a su fondo son cero, de causa no confirmada. En ClearVu 4000–4400 la mediana fue 0,084 m; en Traditional 8000–8400, 0,029 m. La comparación de desarrollo muestra mejoras en varios tramos y empeoramiento en uno; no implica validación universal. La prueba real verifica ausencia de picks en dos áreas sin eco y hash intacto 08c52befce8f3850ee98f7bc42a4b9942f3627b4f5d0fe7474bc019243322bcd.

La ventana principal, perfil y mapa aceptan arrastrar archivos locales y reutilizan la importación existente; un proyecto .echo se abre por separado. Se rechazan URLs remotas, carpetas y mezclas de proyecto y grabaciones.

Regresión Windows con Python 3.13.5 y Qt nativo: 1288 aprobadas, 51 omitidas y 36 advertencias en 153,83 s. Entre las omitidas se encuentra la prueba real, ejecutada separadamente con el archivo indicado y aprobada. Las demás omisiones no son aprobaciones. La ejecución focal conjunta completó 114 pruebas y omitió tres referencias no configuradas. La demostración y el arranque del ejecutable fueron comprobados.


## v0.59.27 RC28 — KMZ de interpretación RSD

La exportación completa de interpretación RSD representa el fondo registrado y los horizontes como líneas coloreadas agrupadas, sin etiquetas ni pines por traza. Se cortan tramos en posiciones o valores ausentes y cruces de antimeridiano; puntos aislados no se dibujan y permanecen en la tabla. Las anotaciones conservan sus puntos. El KMZ contiene interpretation.csv con todas las filas y metadata.json con conteos; las profundidades son atributos, no altitudes absolutas. La exportación individual de picking y su porcentaje no cambian.

En 12MAR24-1523-01.RSD Traditional, sin picking cargado: de 18.322 placemarks a uno con siete tramos, KML de 18.773.485 a 624.149 bytes; se conservaron 19.528 filas CSV. Con fondo registrado cargado como P1: 36.644 observaciones válidas en dos placemarks y 39.056 filas CSV. Se verificó lectura XML/CSV, separación de huecos, cancelación y SHA-256 original 08c52befce8f3850ee98f7bc42a4b9942f3627b4f5d0fe7474bc019243322bcd. No se probó aún la interacción real en Google Earth.

Regresión Windows nativa: 1292 aprobadas, 51 omitidas y 36 advertencias; las omitidas no constituyen aprobación. El arranque GUI y la autocomprobación de la distribución empaquetada pasaron. Una primera ejecución dentro del aislamiento de Codex encontró errores de acceso al renombrar temporales; se repitió fuera del aislamiento. Google Earth no se abrió para esta prueba.

## v0.59.28 RC29 — Importación múltiple RSD

Los lotes RSD abiertos o agregados desde la interfaz omiten los archivos con errores recuperables, mantienen cada archivo como transacción y muestran nombre y motivo de cada fallo. Si todos fallan, o si se cancela, se conserva la sesión previa. El presupuesto de memoria se mantiene y se intenta continuar con archivos posteriores. Lotes mixtos conservan semántica atómica. Pruebas sintéticas y GUI: archivos válidos y corruptos, duplicados, límites y cancelación.

Prueba real con 12MAR24-1523-01.RSD y un archivo temporal dañado: cuatro canales válidos importados, fallo informado y SHA-256 original conservado. Regresión Windows nativa: 1298 aprobadas, 51 omitidas y 40 advertencias; las omitidas no constituyen aprobación.

## Revalidación de fuentes reales de v0.59.28 — 2026-12-16

En Windows y Qt nativo se ejecutaron tests/test_real_sources.py, test_rsd_real_smart.py, test_rsd_index.py, test_rsd_decode.py, test_traditional.py y test_gpr_050.py con ECHODZPRO_TEST_RSD=12MAR24-1523-01.RSD, ECHODZPRO_TEST_TXT=Dickson_2018-11-21_18-53-42to19-10-26_merged_cut2.txt y ECHODZPRO_GPR_TXT=Data_2024-12-02_14-56-58.txt: 54 aprobadas en 50,58 s. Registro: real-sources-05928-current.log en el directorio de desarrollo. La ejecución inicial usó nombres de casos inexistentes y no ejecutó pruebas; se corrigió invocando los módulos completos. Esta evidencia no implica aceptación 2D, validación geológica ni validación en un equipo limpio.

Revalidación adicional de radar aéreo con ECHODZPRO_AIR configurado: 35 pruebas de ReflexW, navegación y exportación aprobadas en 9,06 s; la prueba test_real_all también aprobó en 35,73 s, cotejando muestras y SHA-256 de al menos 16 grabaciones AD1/AD2 distintas. Registros: air-real-05928-current.log y air-bin-05928-current.log. Los resultados verifican la lectura y trazabilidad, no la interpretación física de los retardos ni la correspondencia GPS no confirmada.

Revalidación de referencias locales y datos reales el 2026-12-16: 48 pruebas de índice RSD frente a reference047, procesamiento radar frente a reference052 y calidad frente a reference039, aprobadas en 27,36 s; otras 15 pruebas de pares ReflexW/Bubbles y GPS de BP otro, aprobadas en 10,72 s. Registros: reference-real-05928-current.log y reflex-real-05928-current.log. Los cotejos de orden y coordenadas son relaciones numéricas entre archivos y no confirman cómo se exportaron físicamente ni autorizan invertir automáticamente sus datos.

Revalidación GPR el 2026-12-16: 79 pruebas aprobadas en 17,36 s para test_gpr_051, test_radar_052, test_radar_053, test_radar_054 y test_gpr_migration, configurando el TXT original de Cipreses y reference052/all.mat. Se combinan casos reales, referencias y sintéticos; no representan 79 adquisiciones independientes ni validación geológica de la migración. Registro: gpr-real-05928-current.log.

Revalidación Dickson completa el 2026-12-16: 3 pruebas aprobadas en 10,00 s para TXT y referencias de amplitud y AGC, SEG-Y y coordenadas, y BIN Float32 con CSV UTM, verificando los SHA-256 indicados en reference029 antes y después de la lectura. Registro: dickson-full-05928-current.log. Los SHA-256 de los ZIP de distribución y fuente v0.59.28 coinciden con el manifiesto. Esta comprobación no sustituye la prueba en un segundo equipo.

Revalidación de paridad MATLAB el 2026-12-16: MATLAB R2026a ejecutó las funciones de referencia de SonarDZPRO v3.122 en una copia temporal y generó las referencias de migración, separación y múltiplos. Las dos pruebas de comparación Python/MATLAB aprobaron en 2,58 s, incluyendo seis combinaciones de migración, difracción experimental, separación y predicción/detección de múltiplos. Se usaron muestras de reference039 y datos sintéticos; no valida universalmente ni geológicamente los resultados. Registros: matlab-reference-05928-current.log y matlab-compare-05928-current.log. Las copias temporales permanecen en reference_migration_05928 porque la eliminación fue bloqueada; los originales no se modificaron.

## v0.59.29 RC30 — Mapa por tipo de adquisición

Los tracks con coordenadas compatibles comparten el mapa y se distinguen por modalidad: RSD celeste, sísmica ámbar, GPR magenta y radar aéreo verde. La leyenda identifica los colores; la selección mantiene el color con contorno. En vista de perfil completo se abarcan todos los archivos representables; al acercar el perfil se conserva el seguimiento local. Los tracks sin coordenadas o referencia compatible se indican y no se proyectan arbitrariamente. El botón del mapa abre una ventana no modal; ambos mapas siguen la posición del cursor en el perfil.

Regresión Windows nativa: 1299 aprobadas, 51 omitidas y 40 advertencias. El ejecutable inició y la autocomprobación de la distribución pasó. La prueba de interfaz mezcla cuatro modalidades con coordenadas sintéticas, verifica leyenda, extensión de vista y sincronización de cursor en mapa grande no modal; no es una validación visual con datos reales combinados ni confirma CRS ausentes.

## v0.59.30 RC31 — Picking para SideVu y cálculo Smart

La proyección SideVu permite elegir cualquier horizonte de Traditional/ClearVu de la misma adquisición o cargar un .epick de un canal compatible, sin modificar el catálogo. La identidad y geometría se comprueban al cargar; se asocian tiempos únicos cercanos dentro de una tolerancia ajustable (40 ms por defecto), sin interpolar ni extrapolar. Los pings no emparejados permanecen vacíos. Los metadatos identifican el canal y horizonte.

Smart Picking en RSD, sísmica y radar requiere dos o más anclas: primer Enter calcula en segundo plano; segundo Enter confirma. Una ventana no modal indica progreso indeterminado y permite cancelar; la cancelación no guarda el resultado. Las pruebas de GUI y exportación con dos lados usan datos sintéticos; no demuestran precisión geológica ni cobertura temporal de cada archivo real.

En 12MAR24-1523-01.RSD se cargó el fondo registrado de ClearVu como P1 y se cotejó con SideVu: con coincidencia exacta se encontraron 163/18605 pings de babor y 62/18605 de estribor; con tolerancia de 40 ms se encontraron 16540 y 16501, respectivamente. Los restantes quedan vacíos. La coincidencia temporal aproxima las profundidades y no prueba sincronización física perfecta ni calidad geológica. Los nombres propuestos al guardar derivan de la fuente y el producto; pickings individuales usan _P1, _P2, etc.

Regresión Windows v0.59.30: 1304 aprobadas, 51 omitidas y 40 advertencias; arranque y autocomprobación del ejecutable empaquetado aprobados. Los archivos del Lago Todos los Santos se analizaron por separado: los .seg contienen SEG-Y con retardos por traza que la versión actual rechaza; ver diagnostico_lago_todos_los_santos.md.

## v0.59.31 RC32 — SEG-Y con retardo por traza

Se admiten .seg y SEG-Y con retardos por traza que caen exactamente en la grilla temporal: muestras originales alineadas sin interpolación, máscara NoData, retardo y cantidad de muestras nativas conservados. Los tiempos negativos se admiten en picking para estos perfiles. Guardado/reapertura reconstruye y verifica la fuente; exportación Original SEG-Y realiza copia comprobada del original. Se admiten filtros 1D por tramos válidos; otras operaciones y exportación de capas procesadas se bloquean al no estar validadas para retardos variables. Los archivos con retardos no alineados o cuyo tamaño exceda el presupuesto se rechazan.

En los 15 archivos del Lago Todos los Santos se cotejaron las muestras originales de primera, central y última traza, sus tiempos, máscara y SHA-256. Un archivo real se abrió en GUI y su proyecto se guardó y reabrió conservando geometría, máscara y muestras comprobadas. La prueba es técnica; no valida la interpretación física o datum.

Regresión Windows nativa: 1325 pruebas aprobadas, 52 omitidas y 40 advertencias. La prueba real de .seg omitida en la ejecución general se ejecutó aparte y aprobó; el arranque y la autocomprobación empaquetados aprobaron. Se conserva la restricción de exportación de capas procesadas para retardos variables; copia original verificada y lectura de vuelta aprobadas.

## v0.59.32 RC33 — SEG-Y procesado con retardos

Las capas procesadas de SEG-Y con retardos por traza pueden exportarse cuando cada ventana nativa contiene exclusivamente valores finitos representables en Float32. Se conserva el encabezado por traza, su retardo y número de muestras; se actualiza el formato binario y se verifica relectura completa de geometría, máscara y amplitudes antes de publicar. Los huecos internos, los archivos con cabeceras extendidas y los subconjuntos no se exportan por esta vía. El CRS escogido en Settings no queda embebido en este SEG-Y estándar; la interfaz lo advierte. Se habilitan ganancia y desplazamiento constantes además de filtros 1D. Las ganancias dependientes del tiempo, filtros espaciales y migración continúan bloqueados para esta geometría.

En 20160526120530P-LF.seg con Remove DC se cotejaron de manera independiente cabeceras y muestras de tres trazas exportadas contra la fuente y el cálculo, verificando su SHA-256 intacto. Este ensayo no valida interpretación geológica.

Regresión Windows nativa: 1330 pruebas aprobadas, 52 omitidas y 40 advertencias. Arranque y autocomprobación de distribución aprobados. La prueba real separada de exportación procesada está documentada en segy-processed-real-05932.log.

## v0.59.33 RC34 — Ganancias con retardos variables

Se habilitan AGC, Trace normalize y X-distance decay para SEG-Y con retardos variables. AGC opera por segmentos finitos y su ventana se limita a la longitud nativa por traza; la ganancia horizontal requiere distancias métricas completas y referencia válida. En tres trazas del perfil real 20160526120530P-LF.seg se comparó AGC con un cálculo RMS independiente, conservando máscara y hash original (segy-agc-real-05933.log). Ganancias dependientes del tiempo físico, filtros 2D y migración permanecen restringidos. La auditoría detectó que los filtros espaciales existentes podrían mezclar trazas a ambos lados de saltos GPS y requieren segmentación antes de habilitarlos en esta geometría.

Regresión Windows nativa: 1334 pruebas aprobadas, 52 omitidas y 40 advertencias; arranque y autocomprobación empaquetados aprobados. Las pruebas reales se ejecutaron por separado y no constituyen validación geológica.

### Desarrollo posterior — segmentación para filtros espaciales

Se verificó una primitiva de ventanas por segmentos explícitos que no mezcla trazas entre límites y conserva NoData: 21 pruebas focales aprobadas (spatial-segments-current.log). Aún no está conectada a procesamiento ni interfaz, ni se ha definido una regla automática de separación GPS. En el perfil 20160526120530P-LF.seg, suponiendo WGS84 solo para el diagnóstico, 582 de 1066 distancias consecutivas son cero y la mediana es cero; por ello un umbral basado ciegamente en mediana de separación no es fiable. Falta definir o exponer una política de distancia máxima, registrar sus parámetros, propagar segmentos y halos por bloques y validar con perfiles reales. Los filtros espaciales y migración siguen restringidos para retardos variables.

## v0.59.34 RC35 — Filtros espaciales con segmentos GPS

Se habilitan Running mean X (GPS segments) y Subtract running mean X (GPS segments). Cada receta congela ventana, distancia máxima y referencia geográfica del perfil; la interfaz muestra el nombre de la referencia y permite ajustar el límite. Se propone 50 m como valor inicial, no como umbral universal. Las posiciones repetidas se conservan; saltos mayores, discontinuidades de identidad y coordenadas ausentes separan segmentos; las trazas sin coordenadas quedan NoData. La segmentación se calcula sobre el perfil completo y se mantienen los halos entre bloques. En procesamiento por lotes cada archivo congela su propia referencia.

En 20160526120530P-LF.seg se compararon 5 filas por 1067 trazas contra la operación segmentada independiente, con 50 m y WGS84 como interpretación de prueba; hash original intacto. Las pruebas focales incluyen huecos, tramos y límites de bloque. La migración y otros filtros espaciales siguen restringidos para retardos variables.

Regresión Windows nativa: 1343 pruebas aprobadas, 52 omitidas y 40 advertencias; arranque y autocomprobación empaquetados aprobados. El CRS WGS84 de la prueba real es interpretación configurable, no datum independientemente confirmado.

## v0.59.35 RC36 — Referencia en ganancia por distancia

La ganancia sísmica X-distance decay congela en la receta la referencia elegida en Settings, sin pedir códigos al usuario; el procesamiento por lotes guarda la referencia de cada archivo. El dominio rechaza datos sin coordenadas completas, referencias contradictorias o unidades incompatibles. Las recetas antiguas conservan su comportamiento. En 20160526120530P-LF.seg se cotejaron 5 filas por 1067 trazas con una distancia geodésica calculada independientemente bajo la interpretación WGS84; el original conservó su hash. Esto no confirma el datum de adquisición.

Regresión Windows nativa: 1349 pruebas aprobadas, 52 omitidas y 40 advertencias; arranque y autocomprobación empaquetados aprobados. La prueba con WGS84 es reproducible pero no confirma el datum original.

## v0.59.36 RC37 — Migración sísmica con retardos variables

Kirchhoff y suma de difracción admiten SEG-Y de retardos variables con tiempo inicial negativo mediante recetas específicas que congelan la referencia de coordenadas o exigen espaciamiento nominal verificado cuando no existe navegación. Se conserva el eje temporal y se excluyen las muestras anteriores a cero antes de derivar e integrar; la salida negativa queda NoData. Se mantienen los huecos de soporte en cada traza y los cortes por distancia/identidad. Esta política cambia el comportamiento en el borde cercano a cero frente a usar muestras previas.

Las pruebas sintéticas compararon con una grilla recortada físicamente, con huecos, antialias activado/desactivado, posiciones repetidas y un origen no alineado con cero. En 20160526120530P-LF.seg se migró un tramo de seis trazas bajo supuestos de prueba de velocidad 1500 m/s, apertura 10 m, límite 50 m y WGS84: 300 filas evaluadas, 35 anteriores a cero vacías y hash original conservado. No representa validación del datum ni interpretación geológica. La exportación de capas migradas se rechaza si contiene huecos dentro de ventanas nativas que SEG-Y estándar no preserva.

Regresión Windows nativa: 1359 pruebas aprobadas, 52 omitidas y 40 advertencias; arranque y autocomprobación empaquetados aprobados. Los parámetros del tramo real son supuestos de ensayo, no una calibración de campo.

## v0.59.37 RC38 — Ganancias sobre el tiempo registrado

Energy decay y Gain function usan el tiempo del eje registrado en SEG-Y con retardos variables. La convención explícita es factor 1 antes de cero; no demuestra calibración física del tiempo cero. Las capas usan identificadores internos nuevos y conservan el comportamiento de recetas anteriores. La vista por bloques y los recortes filtrados propagan el perfil, sus retardos y longitud nativa; se verificaron en memoria y disco, incluido guardado/reapertura y exportación procesada.

En 20160526120530P-LF.seg se compararon 5 filas por 1067 trazas de Energy decay contra factores calculados independientemente, respetando máscara, con hash original intacto. La prueba no valida la corrección física de ganancia ni el cero de adquisición.

Regresión Windows nativa: 1368 pruebas aprobadas, 52 omitidas y 40 advertencias; arranque y autocomprobación empaquetados aprobados. La prueba real compara fórmulas, no confirma calibración del tiempo cero.


## 0.59.38 — SEG-Y export reference disclosure

Both export routes disclose that Settings CRS is not embedded in variable-delay SEG-Y. Original headers and byte-identical original export are preserved. The test suite reported 1369 passed, 52 skipped; Windows Qt printed exception 0x8001010d during cancellation tests despite exit code 0. The isolated test passes with both windows and offscreen backends; only windows prints the exception. Root cause remains unverified.

## 0.59.39 - Map interaction

Thicker active and inactive tracks in both maps; auxiliary map uses an explicitly nonmodal tool window. Modeless behavior, profile action and cursor synchronization were tested. User validation on a second Windows computer is pending.

## 0.59.40 - Variable-delay SEG-Y segments

Native trace delays and headers are retained and checked per trace on readback. Original samples must be exactly representable as float32. Output trace IDs are renumbered; source hash and contiguous ID range are in textual headers. Processed status is labeled; the filter recipe and Settings CRS are not embedded. Tested with synthetic and Lago Todos Los Santos data.

## 0.59.41 - Previously processed cut provenance

Cut exports now identify previously baked samples as processed, prevent raw TXT export in that case and warn that earlier recipes are not embedded. Focused tests and full regression passed; field acceptance remains pending.

Revalidación local posterior: 10 pruebas con RSD 12MAR24-1523-01, GPR de
Cipreses y SEG-Y del lago Todos Los Santos, y otras 23 con radar aéreo CIPRE T08
y sísmica TXT Dickson, aprobaron en Qt offscreen. En la segunda ejecución se
omitió una prueba RSD por no configurar su ruta en ese proceso. Los registros
son `real-audit-local.log` y `real-audit-additional.log`, en la carpeta de
desarrollo. Esta comprobación no constituye aceptación en otro equipo ni una
verificación independiente de los hashes de todos los archivos utilizados.

Corrección en 0.59.42: la importación mixta ahora permite
omitir un RSD fallido y cargar los demás archivos válidos, tanto al abrir como al
añadir al proyecto; informa el fallo. Los errores de archivos no RSD mantienen
la política anterior. Regresión Windows: 1382 aprobadas, 52 omitidas y 44
advertencias. Las pruebas sintéticas comprobaron originales intactos y la
transacción del proyecto existente.

Revisión adicional de transacciones en 0.59.42: se inspeccionaron preparación y
reversión de filtros por lotes, protección de fuentes al guardar y publicación
de exportaciones. No se encontró un fallo reproducible en esas rutas. La prueba
focal en Windows de filtros, recortes e importación terminó con 26 aprobadas y
2 omitidas (TXT real no configurado); el proceso salió con código cero y volvió
a imprimir la excepción de Qt/Windows 0x8001010d de causa no confirmada. Esto
no valida sistemas de archivos remotos ni demuestra ausencia de carreras.

Diagnóstico adicional de 0x8001010d: un programa mínimo independiente de
EchoDZPRO, con `faulthandler.enable()`, `QApplication`, `QDialog` y un `QTimer`
que acepta el diálogo, reproduce el mensaje con Qt Windows y termina con código
0; el mismo programa con `QT_QPA_PLATFORM=offscreen` termina con código 0 sin el
mensaje. Microsoft identifica 0x8001010d como RPC_E_CANTCALLOUT_ININPUTSYNCCALL
(https://learn.microsoft.com/en-us/windows/win32/com/com-error-codes-3).
Esto acota la reproducción a la combinación probada de Qt/Windows/faulthandler;
no identifica la llamada concreta ni descarta fallos independientes. No se
desactivó faulthandler ni se cambió el comportamiento de la aplicación.

Revisión local de Merge posterior a 0.59.42: 12 pruebas aprobadas con Qt
offscreen, incluida la unión de fragmentos obtenidos de un TXT real de Dickson.
El SHA-256 del TXT fuente permaneció igual. Se inspeccionó el registro y la
máscara de trazas de hueco, sin detectar un fallo reproducible; esto no sustituye
la validación de la geometría de todas las campañas ni la aceptación en campo.

Revalidación local del picking manual de Dickson: el `.epick` cuyo nombre contiene
`18-36-55to18-53-42` no coincide con ese TXT de 2228 trazas. Su huella sí coincide
con `Dickson2018-11-21_17-29-46to18-20-09_cut2.txt` de 6497 trazas. Con ese
perfil, la prueba de seguimiento sobre las primeras 2001 trazas y tres anclas
aprobó sus límites de diferencia con el picking manual (mediana ≤ 0,3 ms y
percentil 90 ≤ 1,5 ms). Los hashes de ambos archivos no cambiaron. No se cambió
ningún nombre ni se infirió compatibilidad a partir del nombre del archivo.

Mejora en 0.59.43: al cargar un picking cuya huella no
coincide, el aviso muestra el perfil activo e indica que el nombre por sí solo
no demuestra correspondencia. La validación y el catálogo permanecen intactos.
Regresión Windows: 1383 aprobadas, 52 omitidas y 44 advertencias.

Comparación adicional entre etapas aéreas T14 `.10T` y `.12T`: ambas tienen
5598 trazas, 3963 muestras por traza y 2,5 ns de intervalo. Los retardos
(205–772,5 ns) y los campos examinados de posición y elevación de transmisor y
receptor coinciden traza a traza. De 22.184.874 muestras, 10.988.874 son iguales;
la igualdad incluye posibles ceros y no identifica la operación aplicada. Los
SHA-256 de ambos archivos permanecieron intactos durante la comparación. Esto
demuestra continuidad de los campos comparados entre esas dos etapas, no que el
retardo sea corrección topográfica ni que la migración sea físicamente correcta.

Revisión de CRS posterior a 0.59.43: 17 pruebas focales aprobaron con Qt
offscreen; una prueba inicialmente omitida se ejecutó después con las carpetas
BP Dickson y BP otro y también aprobó. Se verificaron las opciones de lectura
BIN y la referencia conocida del BIN Dickson. Esta evidencia no confirma el
datum de otras adquisiciones ni sustituye la inspección cartográfica de campo.

Revisión de suavizado RSD posterior a 0.59.43: seis pruebas focales aprobaron.
Para `12MAR24-1523-01.RSD` se comparó el promedio de tres muestras con un cálculo
independiente en 12 pings distribuidos entre los cuatro canales importados; la
máscara coincidió y el SHA-256 de la fuente no cambió. La muestra no implica
calibración acústica ni validación de todos los posibles ecos.

Corrección de compatibilidad en 0.59.44: las llamadas geodésicas con una
sola pareja usan escalares y devuelven vectores de un elemento. Se compararon
contra el cálculo escalar de pyproj tratando las advertencias de deprecación
como errores. La regresión Windows terminó con 1384 aprobadas y 52 omitidas,
sin las 44 advertencias de NumPy que aparecieron en la ejecución anterior.

Revalidación RSD posterior a 0.59.44: en ClearVu del archivo
`12MAR24-1523-01.RSD` pasó la prueba real con anclas en 8000, 8200 y 8400;
las trazas 8300 y 8350, comprobadas sin eco en la ventana evaluada, no recibieron
picking. El SHA-256 permaneció igual. Esta prueba no establece precisión general
y el fondo registrado por la sonda no constituye una verdad independiente.

Revalidación de exportación de un horizonte de Dickson con el `.epick` manual
cuya huella coincide: TXT, KMZ y Shapefile se escribieron y releyeron con 1 % de
puntos, produciendo 65 observaciones en cada formato. El TXT identifica TWT en
ms; los productos GIS conservan el valor y la unidad, sin convertirlos a una
cota en metros. Se usó WGS 84 como interpretación de prueba para las coordenadas;
los hashes del TXT y del picking permanecieron iguales. La prueba no confirma el
datum ni una referencia vertical absoluta de campo.

Medición local de generación de cuadros con el TXT Dickson de 3920 × 6497,
pasabanda 100–700 Hz, ventana de 1000 trazas y siete posiciones de avance de
50 trazas: primer cuadro 334 ms, mediana de los seis siguientes 20 ms, caché
42,6 MiB; las muestras solapadas coincidieron exactamente y el SHA-256 del
origen no cambió. Son mediciones de una ejecución de render_frame, no una prueba
interactiva ni una garantía de fluidez en otros equipos. Las 45 pruebas focales
de contraste y visor también aprobaron en Qt offscreen.

Prueba portátil adicional de 0.59.44: el SHA-256 del ZIP coincidió con el
manifiesto; se extrajo en un directorio temporal nuevo, se verificó que el único
archivo en la raíz fuera EchoDZPRO.exe y se ejecutó Comprobar.bat con variables
de Python y rutas de plugins Qt eliminadas del entorno. La autocomprobación
terminó con código 0. Se realizó en el mismo computador, no en un equipo limpio
independiente; sigue pendiente la aceptación de usuario de la candidata 2D.

Corrección de precisión espacial en 0.59.46: se detectó
que restar sumas acumuladas globales podía borrar amplitudes pequeñas después de
valores grandes. El promedio ahora calcula ventanas locales y usa una suma más
precisa ante cancelación extrema; los temporales se acotan por bloques. La
regresión Windows terminó con 1407 aprobadas y 52 omitidas. Una medición
sintética de ventana 65 pasó de 0,224 s a 2,205 s; no se garantiza precisión
numérica universal ni ese tiempo en otros equipos. Las variantes XY que además
respetan tramos finitos separados siguen fuera de la distribución.

La revisión posterior añadió un caso extremo en que la suma se desborda aunque
su media sea finita; se calcula la media escalada en ese caso. La regresión
actual pasó 1408 pruebas, con 52 omitidas. En una medición del ajuste final
sobre 5700 × 256 muestras reales del lago Todos Los Santos, ventana 65 tardó
0,69–0,85 s frente a 0,06–0,07 s de la implementación previa, con resultados y
máscaras idénticos en los cuatro casos medidos. No se midió la interacción en GUI;
el SHA-256 de la fuente permaneció igual.

Optimización del promedio espacial en 0.59.47: las sumas locales se calculan
por bloques con halo y compensación para ventanas numéricamente inestables; se
comprueba cancelación entre bloques y durante la compensación. En una medición
de 5700 × 256 muestras reales, ventana 65, el tiempo fue 0,18–0,20 s frente a
0,60–0,77 s de la versión previa; los resultados coincidieron con tolerancia
relativa 1e-11 y absoluta 1e-8, y el hash de la fuente permaneció igual. La
regresión Windows pasó 1412 pruebas, con 52 omitidas. Esta medición no incluye
interacción en GUI ni garantiza precisión universal para todos los rangos.

Preparación de render cancelable posterior a 0.59.47: `render_frame` y el
procesamiento de trazas individuales aceptan una comprobación de cancelación,
propagada a bloques y capas. Pasaron 46 pruebas focales. El visor todavía
renderiza en el hilo de Qt: esta preparación no constituye un worker ni prueba
fluidez; falta gestionar generación de solicitudes, caché, cierre y resultados
obsoletos antes de mover el cálculo en segundo plano.

## 0.59.45 - Segmented trace difference

Trace difference for variable-delay SEG-Y respects GPS segments, missing samples and block halos. A partial evaluation without the previous trace leaves the first result NoData. A real Todos Los Santos profile was checked under WGS 84 and a 50 m test threshold; this does not validate the acquisition datum.


### 0.59.48 — Map track colors
Active tracks use their acquisition color; secondary tracks use a lighter variant. The same rendering applies to both maps.

Trabajo de desarrollo posterior: `viewport_worker.py` implementa un ejecutor
aislado con una tarea activa, coalescencia de la última solicitud, cancelación
cooperativa, caché exclusiva y generación para descartar resultados obsoletos.
El cierre informa si el cálculo todavía no terminó. En Windows nativo aprobaron
45 pruebas focales, incluida igualdad con el cálculo síncrono filtrado y sin
filtrar, reemplazo de solicitudes, cierre y conservación de amplitudes. El
componente todavía no está conectado al visor ni incluido en una entrega; no se
ha medido fluidez interactiva. Antes de integrarlo hay que gestionar los
resultados encolados en Qt, contraste, cambio de perfil/capa, errores y cierre
de ventana, y verificar SideVu y radar aéreo por separado. La aceptación 2D en
otro equipo continúa pendiente.


### 0.59.49 — Viewport processing
Spatial-filter viewport refresh uses a cancellable background worker for ordinary profiles. Initial display and filter application, paired SideVu and surface-relative airborne rendering remain synchronous. Generation checks discard obsolete frames, and close waits without blocking Qt for cancellation. Windows regression: 1421 passed, 52 skipped. The final error-display adjustment was validated separately (16 focused tests); the full run started before that adjustment. Synthetic GUI tests validate cancellation, frame equality, continued event handling and close; no real-file interactive performance claim is made.


### 0.59.50 — Cancelación y comprobación con datos reales
La cancelación se propaga a la evaluación por bloques, a las capas anteriores a migración y al núcleo migratorio. En Windows, la regresión terminó con 1428 aprobadas y 52 omitidas; una prueba adicional del núcleo real de migración se ejecutó por separado. En Dickson_2018-11-21_18-53-42to19-10-26_merged_cut2.txt (3920 x 2037), Running mean X, ventana 65, tres vistas de 600 trazas coincidieron exactamente entre render síncrono y worker. Tiempos síncronos 0,818/0,892/0,793 s; worker 0,805/0,867/0,753 s en una ejecución Qt offscreen. Una solicitud rápida sucesiva descartó la anterior, completó la última en 0,922 s con 97 eventos de temporizador, coincidencia exacta y cierre limpio. SHA-256 del original sin cambios: 32e872aefdea8b358ce93862f6027e73c58484283200c124730ea1f677ec50c0. Estas pruebas automatizadas no demuestran fluidez de interacción manual ni garantizan tiempos en otros equipos.


### 0.59.51 — Captura y cierre
La captura y selección de intensidad esperan el resultado vigente sin iniciar un segundo cálculo. Un cambio de perfil o filtro cancela la captura con aviso; durante el cierre pendiente se deshabilita la interfaz. La captura espera al fin del desplazamiento para actualizar el contraste.

En Windows nativo, la suite final obtuvo 1435 aprobadas y 52 omitidas; arranque y autocomprobación de la demostración empaquetada correctos. Las pruebas de captura, cancelación, reintento y espera durante el desplazamiento son automatizadas y no reemplazan la aceptación en otro equipo.

Revalidación posterior con adquisiciones reales en el código de 0.59.51: 12
pruebas de RSD, sísmica y GPR, una prueba GUI de SEG-Y con retardos variables
y ocho pruebas de radar aéreo aprobaron. En el SEG-Y real
`20160526120530P-LF.seg`, la captura solicitada mientras el filtro espacial
segmentado estaba pendiente generó un PNG releído con las mismas dimensiones y
píxeles que la captura Qt; el cuadro coincidió exactamente con el cálculo
síncrono y el SHA-256 del origen permaneció igual. La prueba pasó una vez en
Qt offscreen y una vez en Windows nativo. El primer intento, simultáneo con
otras pruebas gráficas, terminó con access violation y no se considera aprobado;
la repetición nativa emitió la excepción Qt 0x8001010d ya observada y terminó
con código 0. No se ha determinado la causa del fallo nativo ni se puede excluir
su relación con la aplicación. WGS 84 y el límite de 50 m se usaron como
supuestos de prueba; no validan el datum ni la interpretación geológica.
Registros: `real-05951-revalidation.log`, `real-segy-gui-05951.log`,
`real-air-05951-revalidation.log`, `real-capture-spatial-current.log`,
`real-capture-spatial-offscreen.log` y `real-capture-spatial-windows.log`.

Una repetición posterior aislada con el plugin `faulthandler` habitual volvió a
terminar con access violation (`real-capture-repeat-1.log`). Para diagnóstico,
cuatro ejecuciones posteriores de la misma prueba con el plugin de pytest
deshabilitado terminaron con código 0 (`real-capture-nohandler.log` y
`real-capture-nohandler-1.log` a `-3.log`). Esta diferencia no demuestra la
causa ni descarta un defecto de la aplicación; se conserva el riesgo abierto y
no se modifica la configuración normal de pruebas ni del programa.

Seguimiento: en cinco procesos secuenciales con el plugin habitual, la prueba
de captura real tuvo cuatro salidas 0 y una salida -1073740771; la prueba GUI
de importación del mismo SEG-Y, sin filtro ni captura, también obtuvo cuatro
salidas 0 y una salida -1073740771. Ambos fallos registraron 0x8001010d seguido
de access violation, por lo que la captura y el nuevo worker no son condiciones
necesarias para reproducir el fallo. Un programa independiente con diálogo Qt,
thread NumPy y `faulthandler` reprodujo 0x8001010d en tres procesos con salida 0,
sin reproducir access violation. La causa de este último sigue sin identificarse.
Registros `real-capture-diagnostic-normal-*.log`,
`real-import-diagnostic-normal-*.log` y `qt-thread-fault-min-*.log`.

Comparación adicional, con cinco procesos independientes por grupo: la prueba
GUI de importación terminó cinco veces con código 0 con Qt Windows y el plugin
`faulthandler` de pytest deshabilitado, y cinco veces con código 0 con Qt
offscreen y el plugin habitual. Un ejecutor Python sin pytest importó el mismo
SEG-Y y comprobó imagen, máscara y SHA-256 en diez procesos: cinco sin
`faulthandler` y cinco con `-X faulthandler`, todos con código 0. Los cinco con
el diagnóstico activado registraron 0x8001010d; ninguno registró access
violation. Un caso mínimo adicional con 100 diálogos e hilo NumPy reprodujo
0x8001010d en cuatro de diez procesos, todos con código 0, y no reprodujo el
aborto. Son muestras pequeñas; no identifican la causa de la salida anómala ni
prueban que el ejecutable sea inmune. Registros `real-import-nohandler-*.log`,
`real-import-offscreen-*.log`, `real-import-standalone*.log` y
`qt-finfo-fault-min-*.log`.

Reducción posterior: un caso pytest independiente que no importa EchoDZPRO,
con QDialog, QThread y NumPy, reprodujo en uno de cinco procesos la misma
secuencia 0x8001010d/access violation y la misma salida -1073740771; cuatro
terminaron con código 0 (`pytest-qthread-fault-*.log`). Esto demuestra que el
aborto puede ocurrir sin EchoDZPRO, pero no descarta errores independientes en
la aplicación. El código de CPython 3.13.5 instala un manejador vectorizado en
Windows que registra excepciones y continúa la búsqueda del siguiente
manejador: https://github.com/python/cpython/blob/v3.13.5/Modules/faulthandler.c
Por ello, el texto 0x8001010d por sí solo no demuestra que el proceso terminara;
el código de salida debe evaluarse por separado.

Como control diagnóstico se mantuvo `faulthandler` activo configurando solo el
volcado del hilo actual, sin modificar la configuración normal. Cinco pruebas
de importación real terminaron con código 0 y las cinco registraron 0x8001010d;
diez procesos del caso mínimo terminaron con código 0, dos con 0x8001010d.
Los mensajes se conservaron en stderr. El número limitado de repeticiones no
prueba causalidad ni justifica adoptar esa configuración como solución. Las
primeras cinco pruebas con ese control usaron un stderr capturado por pytest y
no permiten inferir ausencia de mensajes. Los casos reproducibles están en
`diagnostics/`; registros `real-import-single-visible-*.log`,
`pytest-qthread-single-visible-*.log` y `diagnostic-handler-single-fd.log`.

Contraste independiente adicional de la media espacial segmentada sobre el
SEG-Y real `20160526120530P-LF.seg`: se compararon las 5700 × 1067 muestras
con una referencia NumPy y distancias `pyproj.Geod` calculadas por separado,
incluidos cuatro límites de bloque y la máscara NoData. La tolerancia fue
relativa y absoluta 1e-6 tras cuantizar a Float32. La referencia y la salida
ocuparon aproximadamente 48,7 MB cada una; no se midió el pico total de RAM.
Bajo WGS 84 y un umbral de 50 m, elegidos solo para la prueba, no se detectaron
rupturas GPS ni coordenadas ausentes; no se atribuyen esas propiedades a otras
campañas. El SHA-256 del archivo quedó intacto:
`f66e1d75352a70a26aa04853629aa7a0db8716c784b8552d7d57ad37018b0986`.
La prueba independiente y siete casos sintéticos aprobaron
(`real-segmented-independent-verified.log`). No valida el datum original ni la
interpretación geológica, y la incidencia nativa de Windows sigue abierta.

Sensibilidad adicional del Smart Picking en 0.59.51. Con el picking manual de
Cipreses y tres intervalos de 251 trazas, usando dos o tres anclas derivadas de
esa misma referencia, la cobertura fue de 249–251 trazas. La mediana de la
diferencia varió entre 8,30 y 34,06 ns; el percentil 90 varió entre 19,47 y
176,51 ns. En el intervalo 525–775, dos anclas dieron P90 176,51 ns y tres
anclas P90 20,54 ns; en 337–587 añadir un ancla empeoró el P90 de 36,73 a
157,86 ns. En el primer caso la guía se aleja del manual, pero el reflector
manual permanece dentro del radio de búsqueda; el resultado sigue una rama
distinta durante numerosas trazas. Los valores son compatibles con ambigüedad
de fase o reflectores, sin demostrar por sí solos la causa. No se aplicó filtro.

En Dickson, con pasabanda 100–700 Hz y corredor de ±5 ms, tres intervalos
consecutivos con dos y tres anclas tomadas del picking manual dieron medianas de
0,18–2,93 ms y percentiles 90 de 0,95–4,30 ms. En el último intervalo se
obtuvieron 2493 resultados válidos de 2496 posibles. Los hashes de los cuatro
archivos permanecieron iguales. Las referencias manuales incluyen interpolación
y no son una verdad geológica independiente; estos resultados solo describen
esos perfiles y anclas. La variabilidad observada impide concluir calidad
uniforme o paridad general con MATLAB. Registros
`gpr-anchor-sensitivity-current.log`, `gpr-anchor-guide-current.log`,
`gpr-anchor-cause-current.log` y `dickson-smart-spans-current.log`; scripts
reproducibles en `diagnostics/`.

En la revalidación se intentó primero asociar por nombre el `.epick` de
Dickson con el TXT `18-36-55to18-53-42`; la prueba falló correctamente por
incompatibilidad de huella (`picking-reference-05951-current.log`). Al usar el
TXT `17-29-46to18-20-09` identificado por la huella, la prueba pasó
(`picking-reference-matched-05951.log`). También pasó la regresión de GPR con
el picking manual (`gpr-smart-manual-05951-current.log`).

Se preparó un corpus GPR sintético reproducible con reflectores paralelos,
cruzados, inversión de fase y un hueco de seis trazas, usando dos o cuatro
anclas (`diagnostics/gpr_synthetic_corpus.py`). En el caso de hueco se
obtuvieron 115 resultados de 121, sin rellenar las seis trazas ausentes. En la
inversión de fase extrema la cobertura bajó a 90/121 y 106/121. El cruce exacto
es ambiguo por construcción; el corpus no demuestra por sí solo la causa de la
divergencia en Cipreses ni valida calidad de campo. No se cambió el algoritmo.
Registro `gpr-synthetic-corpus-verified.log`.

Evaluación adicional separando procedencia: el picking GPR contiene 46 puntos
manuales y 580 interpolados; el sísmico, 430 manuales y 6063 interpolados. Se
excluyeron las posiciones de ancla y se compararon solo los puntos manuales
disponibles. En GPR, según intervalo y anclas, hubo 13–21 puntos evaluables por
caso, con medianas de 8,12–152,50 ns y P90 de 23,49–173,81 ns. En sísmica,
hubo 113–168 puntos evaluables por caso, con medianas de 0,28–2,58 ms y P90 de
1,03–4,36 ms. Algunos puntos sin resultado no entran en esos errores; el conteo
por caso figura en `picking-manual-holdout-current.log`. Las anclas siguen
derivadas de la misma interpretación y no hacen independiente la referencia.

Un barrido exploratorio de radios GPR 16, 32, 48 y 96 muestras no produjo una
opción que mejorara todos los tramos: un radio menor redujo el error en un caso
y lo incrementó sustancialmente en otros (`gpr-radius-compare.log`). No se ha
cambiado el valor predeterminado ni se considera resuelta la sensibilidad.

Se ensayaron también, fuera del código de producción, dos variantes de
correlación de fase. Una mejoró algunos casos, incluida la cobertura de la
inversión de fase sintética, pero empeoró de manera considerable otro tramo de
Cipreses; la otra degradó varios resultados. Ninguna mejora todos los casos
observados. Los hashes de origen y referencia permanecieron intactos; no se
incorporaron las variantes. Registro `gpr-phase-compare.log`.

Se exploró, también fuera de producción, una medida de ambigüedad basada en la
separación de dos trayectorias obtenidas al perturbar levemente el costo. En
escenarios sintéticos simples distinguió las dos ramas simétricas del caso de
una sola reflexión; esos escenarios son artificiales y el umbral es
exploratorio. En Cipreses la medida señaló uno de los dos casos con gran
diferencia frente al picking manual, pero no el otro: no es un indicador fiable
de exactitud y no se incorporó. Los resultados dependen de anclas derivadas de
la misma interpretación; se conservaron los hashes. Registros
`gpr-ambiguity-controlled.log` y `gpr-ambiguity-real.log`.

Otra variante experimental aumentó la penalización de cambios entre trazas de
0,12 a 0,4. Mejoró varios puntos manuales reservados de Cipreses, pero en un
reflector curvo sintético con competidor el P90 pasó de 0,44 a 16 muestras,
con cobertura 121/121 en ambos. La continuidad más fuerte puede seguir una
geometría equivocada sin generar huecos, por lo que no se incorporó. El caso
es reproducible con `diagnostics/gpr_curvature_challenge.py`; no representa por
sí solo una distribución de campo. Otras pruebas y sus límites figuran en
`gpr-structural-holdout.log`, `gpr-structural-stress.log` y
`gpr-structural-seeds.log`. Las fuentes reales conservaron sus huellas.

Se probaron otras dos alternativas fuera de producción: penalizar la variación
respecto a la pendiente de la guía y usar una penalización de segunda
diferencia. La primera no resolvió el contraejemplo curvo; en el barrido de la
segunda, los errores P90 frente a puntos manuales reservados aumentaron en
algunos tramos de Cipreses. El prototipo de segundo orden usa estados de pares
de candidatos y costo aproximado O(trazas × 32³); su pico de RAM no se midió.
Ninguna variante se incorporó. Registros `gpr-residual-compare.log`,
`gpr-residual-holdout.log` y `gpr-second-order-compare.log`. Una prueba sintética
de invariantes comprobó anclas, NoData, corredor y escala positiva por traza;
esa prueba no establece exactitud geológica (`gpr-invariants-current.log`).

Un prototipo adicional puntuó la similitud de forma de onda entre candidatos
de trazas contiguas, separando los tramos en los huecos. Con tres pesos de
prueba no resolvió los dos tramos de mayor diferencia frente a los puntos
manuales reservados y uno de los pesos empeoró otro tramo. Conservó anclas y
huecos sintéticos. En ocho ejecuciones de una ventana de 251 trazas, las
medianas fueron 0,0465 s para el original y 0,0674 s para una variante, en un
solo equipo; no se midió el pico de memoria. No se incorporó al programa.
Registros `gpr-neighbor-compare.log` y el script de medición correspondiente
en el directorio de desarrollo. Los hashes de los archivos originales no
cambiaron; las referencias manuales no son verdad geológica independiente.

Auditoría de anotaciones SideVu estimadas sobre fondo: una hipótesis inicial de
unidades incorrectas en coordenadas proyectadas se obtuvo anulando mediante
mock la restricción de la función de posición. La ruta real exige coordenadas
geográficas, por lo que ese supuesto no demuestra un defecto alcanzable y se
descartó la modificación propuesta. Con un perfil sintético geográfico, rumbo
norte y fondo plano, CSV, MAT y KMZ coincidieron con un cálculo independiente
de `pyproj.Geod` y conservaron unidades en grados; una muestra nativa
enmascarada fue rechazada. Estas son pruebas de la convención geométrica, no de
la posición real de un objeto. La batería de exportaciones y estos casos
terminaron con 25 aprobadas en Qt Windows (`ground-export-current.log`).


### 0.59.52 — Eje temporal de radar
Smart Picking comprueba intervalos crecientes y uniformidad dentro del redondeo de coma flotante; los resultados entre muestras usan las coordenadas vecinas reales del eje. La corrección responde a un caso sintético pequeño, sin afectación confirmada en los archivos reales. No resuelve la sensibilidad a anclas ni la incidencia nativa de Windows.

Regresión Windows: 1447 aprobadas y 54 omitidas; arranque y autocomprobación empaquetados correctos. La batería focal con GPR real pasó 41 pruebas y omitió 3 referencias sísmicas no configuradas. Los casos de eje incluyen incrementos decimales de 8192 muestras, un salto sintético de 9e-6 ns, un eje no creciente y la interpolación entre coordenadas nativas. La incidencia nativa de Windows y la aceptación 2D siguen abiertas.


### 0.59.53 — Smart Picking y capa visible
Los modos sísmicos Auto, Positive, Negative y Absolute y el seguimiento RSD leen la capa procesada activa. Las muestras RSD se evalúan en índices nativos antes del remuestreo visual; se preservan anclas válidas, NoData y cancelación. En ClearVu real con Sonar Mean 3 y sísmica Dickson con FFT Band-pass, el worker coincidió con evaluación directa de la capa y los hashes no cambiaron; no se afirma precisión geológica. La sensibilidad del seguimiento GPR y la incidencia nativa de Windows siguen abiertas.

Regresión Windows: 1459 aprobadas y 56 omitidas; arranque y demostración empaquetada correctos. Las dos pruebas reales opcionales se ejecutaron aparte y aprobaron en Qt offscreen (`smart-processed-real-final.log`); los datos originales conservaron sus hashes. Los casos sintéticos cubren polaridades, capas, RAW3 provisional, anclas, NoData y cancelación. No demuestran exactitud general de seguimiento.


### v0.59.54 — Recorte de RSD

Se habilita la selección de un intervalo de adquisición y la exportación RSD nativa de registros completos de todos los canales, con verificación de reindexación y sin modificar el origen. Los filtros, pickings y anotaciones no se incorporan al RSD. El sistema rechaza registros sin tiempo y archivos de destino existentes. No se validó interoperabilidad con Garmin ni se ejecutó MATLAB.

La regresión Windows nativa obtuvo 1464 aprobadas y 59 omitidas; el modo offscreen dio 1463 aprobadas, 59 omitidas y una falla de ancho de control que pasó en Windows nativo. Se probaron por separado los RSD 12MAR24-1523-01 y 12MAR24-1254-02, incluida la reapertura y comparación de muestras y máscaras de los canales. Se comprobaron la cancelación, la interfaz sintética, el arranque y la demostración. La aceptación por el usuario y las limitaciones previas de la candidata 2D siguen pendientes.


### v0.59.55 — Cut y Merge de radar y RSD

Cut de radar exporta intervalos originales a SEG-Y radar de EchoDZPRO y los relee antes de publicar. Merge de radar admite perfiles compatibles de la misma modalidad, conserva muestras, máscaras, coordenadas y procedencia; en Reflex conserva las identidades de cabecera por traza. No se insertan trazas de relleno entre perfiles. Algunos tipos de navegación auxiliar y retardos SEG-Y no están admitidos. El producto usa metadatos privados de EchoDZPRO; su interoperabilidad externa no se ha validado. Los filtros, pickings y anotaciones no se integran en estas salidas.

Merge RSD se limita a segmentos con cabeceras idénticas y relojes ordenados sin solapamiento. No se admite aún la unión de grabaciones con distintas épocas o cabeceras; no se modifican sus tiempos ni se afirma interoperabilidad Garmin.

Regresión Windows nativa anterior a los últimos ajustes focales: 1470 aprobadas y 66 omitidas. La comprobación focal posterior obtuvo 19 aprobadas, con GPR y radar aéreo reales, dos cabeceras Reflex distintas, guardado y reapertura de proyecto, y segmentos RSD reales. La aceptación por el usuario y las limitaciones previas de la candidata 2D siguen pendientes.


### v0.59.56 — Inferno y paletas importadas

Inferno usa la tabla RGB de 256 entradas de la referencia suministrada. La importación acepta JSON o CSV con 256 tripletas RGB, valida límites y colisiones, no ejecuta código y almacena las tablas por usuario. Block Palette deshabilita la importación. La paleta se comparte entre la vista y la exportación. Contraste y proyección permanecen independientes.

Regresión Windows nativa: 1476 aprobadas y 67 omitidas. Una prueba focal posterior adicional del botón de importación pasó. En la referencia real, tanto JSON como CSV coincidieron con Inferno y la tabla, índices y máscara reprodujeron el PNG de referencia píxel por píxel. Esto no valida la proyección ni la interpretación física SideVu de tres bytes. La aceptación 2D y las limitaciones previas siguen pendientes.


### v0.59.57 — Contracción con márgenes y V. E.

Los botones de contracción se marcan en rojo al llegar al perfil completo. Dos pulsaciones adicionales habilitan la contracción más allá del límite por eje (hasta 16 veces el rango completo); los márgenes usan el fondo del visor. El indicador se denomina V. E. y conserva su edición y cálculo físico. Reset restaura los límites. La visualización no modifica las muestras originales.

Regresión Windows nativa: 1482 aprobadas y 68 omitidas. Las pruebas focales posteriores cubren ambos ejes, SideVu y sísmica, fondos claro y oscuro, valor físico y conversión de márgenes entre traza y distancia. Una prueba adicional con 12MAR24-1523-01.RSD comprobó SideVu y el hash del original. La aceptación 2D y las limitaciones previas siguen pendientes.


### v0.59.58 — Ajustes de filtros y exportación RSD

Las ganancias radar Energy decay y Gain function indican que se refieren a la primera muestra almacenada; no se ha confirmado la semántica física de los delays Reflex. Se habilitan deconvoluciones aéreas por traza y media, resta y diferencia espaciales segmentadas por GPS en perfiles Reflex con delays de cabecera iguales a cero. Se usa el CRS configurado y el usuario debe introducir la separación máxima; no se infiere. Los perfiles con retardos no nulos y combinaciones de rejillas aún no validadas se rechazan. Un delay de cabecera cero no demuestra calibración física del origen temporal.

Las imágenes acústicas RSD pueden exportarse como original o procesadas, desde el producto o la capa seleccionada. La planta SideVu puede aplicar las capas visibles de cada lado; se conservan máscaras, metadatos de receta y aviso de la interpretación provisional de tres bytes. No se crea un RSD nativo procesado.

Regresión Windows nativa anterior al ajuste focal del alcance por modalidad: 1496 passed, 75 skipped in 403.38s (0:06:43). Prueba focal posterior del alcance: 5 aprobadas. Con RSD 12MAR24-1523-01, radar aéreo CIPRE T08 .00T/.99T y SEG-Y Lago Todos Los Santos se ejecutaron 49 pruebas combinadas sintéticas y reales; incluyen comparación independiente, saltos GPS, bordes de bloques, cancelación, exportación/relectura y hashes de originales. No valida paridad ReflexW ni interpretación geológica. La aceptación 2D y otras limitaciones anteriores siguen pendientes.


### v0.59.59 — Retiro de SideVu capture and enhancement

Se eliminan la herramienta, sus componentes locales y en línea y los modelos asociados del paquete. La captura PNG normal permanece disponible. Regresión Windows nativa: 1478 aprobadas, 75 omitidas; verificación del paquete y lecturas sintéticas: aprobadas. Las pruebas omitidas no se consideran aprobadas y siguen vigentes las limitaciones anteriores.


### v0.59.60 — Contraste de picking, checkpoints y selector por tipo

La vista previa usa el color del horizonte y los horizontes nuevos eligen un color distinto a la paleta activa; se conserva el color elegido previamente. History permite restaurar con un clic y guardar hasta 20 checkpoints de sesión independientes del historial normal, con respaldo antes de restaurar. Los checkpoints no se guardan en el proyecto y retienen referencias a datos en memoria. El selector filtra archivos por familia y activar una familia distinta importada selecciona su primer archivo. Regresión Windows nativa: 1487 aprobadas y 75 omitidas. Prueba separada con RSD 12MAR24-1523-01: aprobada con hash original sin cambios. Verificación del paquete y lecturas sintéticas: aprobadas. Los casos omitidos y la aceptación 2D permanecen pendientes.


### v0.59.61 — Eje horizontal y simplificación de View

Se trasladó Horizontal axis a Settings y se retiraron tres opciones visuales de View. Se verificó la conversión y la V. E. para separación uniforme e irregular, selección de picking, coordenadas y mediciones A–B terminadas; los huecos GPS permanecen sin datos y su distancia es una cota inferior. Las mediciones o trazos en curso se cancelan y el diagnóstico temporal de múltiples se oculta al cambiar el eje. Pruebas focalizadas: 107 aprobadas; pruebas reales separadas GPR Cipreses y SideVu RSD: 2 aprobadas. Regresión Windows: 1494 aprobadas, 75 omitidas. Arranque y lectores sintéticos del paquete: aprobados. Casos omitidos y aceptación 2D siguen pendientes.


### v0.59.62 — Goma circular de picking

La goma del horizonte activo usa un círculo en píxeles lógicos de pantalla, ajustable con + y -, y admite clic y arrastre con una sola operación reversible. El barrido se prueba contra las posiciones visibles del picking; los puntos sin posición GPS no se borran en la vista de distancia. Esc descarta el barrido en curso. Se verificaron zoom, selección de horizonte, previsualización, huecos GPS y deshacer. La prueba separada con RSD 12MAR24-1523-01 aprobó y comprobó el hash original. Regresión Windows: 1500 aprobadas y 76 omitidas. Paquete y lecturas sintéticas: aprobados. Los casos omitidos y la aceptación 2D permanecen pendientes.
