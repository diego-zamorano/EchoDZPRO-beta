# Diagnóstico de archivos — Lago Todos los Santos

Revisión local de la carpeta `2016.05.26 - Lago Todos Los Santos`: 15 archivos `.seg`, 16 `.odc`, 15 `.CSV` y 3 `.logdoc`. Los originales no se modificaron.

Los `.seg` son perfiles SEG-Y procesados de SyQwest Bathy2010: muestras enteras de 16 bits big-endian, 1000 muestras por traza e intervalo de 50 µs. Se examinaron las cabeceras y longitudes de cinco archivos. El primero tiene 1067 trazas y retardos entre -7 y 228 ms; los otros cuatro tienen entre 267 y 8110 trazas y retardos variables. Las coordenadas de cabecera usan segundos de arco con escala -1000, y un punto comparado concuerda con la posición aproximada y los CSV. No se verificó de manera independiente el datum.

EchoDZPRO v0.59.30 no importa estos archivos: no reconoce `.seg` y, al probar una copia temporal con extensión `.sgy`, el lector rechazó los retardos que varían por traza. Para admitirlos es necesario preservar el tiempo inicial de cada traza y representar los tramos sin datos; no es seguro eliminarlos o suponer que todas las trazas empiezan en cero.

Los CSV contienen mensajes de navegación $SDODC. Los `.odc` contienen mensajes $PNTI con datos binarios; su interpretación aún no fue validada. Los `.logdoc` llevan cabecera StarfishScanlineLog y podrían corresponder a sonar lateral, pero no existe un lector comprobado en esta revisión.

## Avance de compatibilidad

Se agregó en desarrollo una comprobación previa de geometría SEG-Y, todavía no conectada al programa. Los 15 .seg fueron comprobados: todos tienen 1000 muestras por traza y 50 µs de intervalo; sus retardos se pueden alinear exactamente sobre una cuadrícula común sin interpolación. La cuadrícula resultante varía entre 1200 y 5840 muestras según el archivo. Las huellas SHA-256 de todos los originales coincidieron antes y después. La comprobación tiene tres pruebas sintéticas aprobadas de integridad, límites y cancelación. Registro: preflight-todos-santos.log. Esto aún no habilita la importación: faltan representación reversible de retardos, tiempos negativos en picking y revisión de procesamiento/exportación y reapertura.

## Implementación v0.59.31 RC32

Se habilita la lectura de estos SEG-Y, con alineación exacta y huecos NoData. Las muestras de tres trazas por archivo se cotejaron contra los 15 originales, cuyos hashes no cambiaron. Se verificó la reapertura de un proyecto real y la copia fiel del original. La exportación procesada y las operaciones distintas de filtros 1D permanecen bloqueadas para esta geometría mientras no se validen; la referencia WGS84 para coordenadas geográficas es una interpretación configurable, no una prueba del datum.

## Implementación v0.59.32 RC33

La exportación procesada conserva retardos y ventanas de traza cuando sus muestras son finitas y representables, con comprobación antes de publicar. La referencia de coordenadas elegida en Settings no se incorpora a este SEG-Y estándar. Ganancia y desplazamiento constantes están habilitados; otras operaciones no validadas continúan restringidas.

## Implementación v0.59.33 RC34

AGC y normalización por traza se habilitan sobre segmentos válidos. La ganancia por distancia requiere geometría métrica completa y referencia válida; para coordenadas geográficas sin referencia no se calcula automáticamente. Las ganancias dependientes del tiempo, filtros espaciales y migración continúan en validación.

## Implementación v0.59.34 RC35

Se habilitan las medias espaciales segmentadas por GPS, con distancia máxima editable (50 m iniciales, que debe ajustarse a la campaña) y referencia congelada por archivo. GPS ausente se conserva como hueco. Se verificó el perfil real indicado con WGS84 como interpretación, no como datum independiente confirmado.

## Implementación v0.59.35 RC36

La ganancia por distancia puede utilizar la referencia seleccionada en Settings y guardarla en la receta, siempre que toda la navegación sea válida. La referencia WGS84 para el perfil de prueba sigue siendo una interpretación configurable.

## Implementación v0.59.36 RC37

La migración sísmica con retardos variables se habilita para tiempos físicos no negativos; los datos previos a cero quedan vacíos y no participan en la derivada. Velocidad, geometría y referencia deben verificarse para cada campaña. El tramo real probado no constituye validación geológica.

## Implementación v0.59.37 RC38

Energy decay y Gain function usan el tiempo registrado; para tiempos anteriores a cero se aplica factor 1. La interpretación física del tiempo cero requiere confirmación.
# Revisión adicional de exportación SEG-Y con retardos variables

La copia ORIGINAL conserva el archivo fuente exactamente; la capa procesada conserva
las cabeceras de coordenadas originales. En ambos casos la referencia elegida en
Settings no se incorpora al SEG-Y. Las dos vías de exportación de la interfaz
informan ahora esta limitación antes de continuar y no solicitan una referencia
que no se escribe. Esto no verifica ni asigna el datum de la adquisición.

La revisión también identificó que la exportación de ciertas capas radar procesa
la matriz completa en memoria, y que exportar un recorte de SEG-Y con retardos
variables se rechaza explícitamente. Quedan pendientes la evaluación del
presupuesto de memoria y el soporte seguro del recorte. Stack local equivale al
Running mean X ya disponible por segmentos GPS; Trace difference y promedios o
medianas XY permanecen bloqueados para retardos variables hasta validar máscaras,
bordes y discontinuidades. La mediana XY actual es separable. Véase la
implementación de Trace difference en desarrollo descrita a continuación.

En 0.59.45, Trace difference segmentado usa la diferencia con la
traza anterior solo dentro del mismo tramo GPS; el inicio de tramo es cero,
las posiciones sin GPS y las muestras sin vecino válido son NoData. En una
evaluación parcial sin la traza anterior, el primer resultado queda NoData.
Se compararon independientemente cinco filas por 1067 trazas reales bajo una
interpretación WGS 84 y umbral de prueba de 50 m; la fuente no cambió. Esto no
confirma el datum ni valida geológicamente el perfil.

Se evaluó un prototipo de exportación GPR por bloques. En una prueba sintética
1024 × 12000, la memoria residente máxima durante exportación NPZ fue 349,13 MiB
en la versión anterior y 350,00 MiB en el prototipo. Una sola medición no prueba
una mejora; el prototipo se retiró de esta entrega y se requiere estudiar otros
formatos y presupuestos.

Desde 0.59.40, el corte con retardos variables vincula cada
ID con su cabecera original y compara la relectura por tiempos nativos. Los IDs
se renumeran al reabrir; el rango original y SHA-256 figuran en el texto SEG-Y.
La cuadrícula común puede reducirse al cortar los retardos extremos. La operación
rechaza muestras originales que no se representen exactamente en Float32.
Los segmentos indican si están procesados, pero no incorporan la receta de filtros
ni la referencia de coordenadas seleccionada en Settings.
Una revisión posterior detectó que un recorte previo con filtros incorporados
podía etiquetarse como original. Desde 0.59.41, Cut comunica esa
procedencia al exportador y señala que la receta anterior no está incorporada.
Se verificó además que un segmento de una sola traza con retardo positivo se
reabre con el tiempo correcto en el eje, pero sin el atributo `segy_delays_ms`.
La validación futura no debe usar la presencia de ese atributo como sustituto
de la comparación de los tiempos y muestras originales de cada traza.

Se evaluó un prototipo XY que separa tramos finitos en tiempo y trazas y respeta
segmentos GPS. En una matriz sintética de 5700 × 256 y ventanas 9 × 5, tardó
aproximadamente 1,14 s para promedio y 6,05 s para mediana por bloque. No se
incorporó a la candidata por su rendimiento; requiere optimización y validación
independiente. La mediana histórica es separable, no rectangular.

Una ruta rápida experimental para la mediana produjo 0,282 s con ventana 3 y
7,516 s con ventana 65 sobre 5700 × 256; el pico de memoria del proceso varió
entre 122,8 y 140,9 MiB en esa medición. No se integró: aún requiere controlar
ventanas grandes, desbordamiento de identificadores y cancelación, además de
validación de bloques y datos reales. Las mediciones son de un equipo y una
matriz sintética; no predicen la respuesta interactiva del programa.

Otro prototipo aislado de promedio XY segmentado agrupó ventanas cercanas a
huecos y mantuvo los casos sintéticos comprobados. En 5700 × 256 muestras con
0,2 % de ausentes, dos pasadas tardaron 0,224 s con ventana 9 y 2,019 s con
ventana 65. No se integró: aún requiere medir memoria, validar halos y datos
reales y resolver el costo interactivo de ventanas grandes.

El mismo enfoque coincidió con 961 comparaciones independientes para cada una
de las ventanas 9 y 65 en 256 trazas reales, y con pruebas sintéticas de halos,
dos capas y cancelación. Sin embargo, una ventana extrema de 4096 muestras tardó
49,52 s en 5700 × 32 datos sintéticos. Se mantiene fuera del programa hasta
acotar el trabajo por llamada o ejecutar en segundo plano con cancelación y
verificar memoria; las mediciones no validan el datum ni la geología del perfil.

Se probó además una estrategia con sumas acumuladas por tramo y una cota de
error conservadora. Pasó los casos adversariales, pero obligó a recalcular más
de un millón de ventanas en la matriz sintética y tardó 112,466 s con ventana
4096. No se integró; la cota utilizada no resulta viable para el visor síncrono.
