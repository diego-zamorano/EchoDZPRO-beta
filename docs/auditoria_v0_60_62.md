# EchoDZPRO 0.60.62 — Smart Picking sísmico

El seguimiento de reflectores sísmicos rechazaba intervalos mayores a 4.000
trazas o 16 millones de muestras. El error se mostraba solo en la barra de
estado. El archivo Dickson usado en la prueba contiene 6.497 trazas y permite
reproducir el rechazo al marcar cinco anclas distribuidas a lo largo del perfil.

Los intervalos largos se procesan ahora en bloques limitados, unidos únicamente
en anclas marcadas por el usuario. Cada bloque recibe la misma pila de filtros
seleccionada. Se mantienen las anclas exactas; no se crean anclas artificiales.
Si hay dos anclas consecutivas demasiado separadas, se pide añadir una ancla
intermedia. Los errores se presentan en una ventana y los puntos en curso se
conservan. La vista previa debe aceptarse con Enter o el visto verde.

Las pruebas con el TXT real de 6.497 trazas y FFT Band-pass 100–700 Hz usaron
cinco puntos de control, no un reflector validado. Comprueban que el programa
calcula y acepta el resultado, no la exactitud geológica del picking. El archivo
de adquisición se mantiene inalterado. La continuidad de la trayectoria y su
interpretación requieren revisión visual del usuario.

Con cinco anclas tomadas del picking manual de referencia y el mismo pasabanda,
la diferencia mediana fue 0,53 ms, percentil 90: 3,80 ms, percentil 99: 7,97 ms.
Estos valores comparan dos interpretaciones, no una verdad de campo; en las zonas
con mayor discrepancia pueden ser necesarias más anclas. El archivo `.epick`
tiene un nombre distinto al TXT, pero su huella identifica este perfil Dickson.
Un primer intento con el TXT sugerido por el nombre del `.epick` falló por huella
distinta; la prueba pasó al usar el TXT identificado por su huella.
