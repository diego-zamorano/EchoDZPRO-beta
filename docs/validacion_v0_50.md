# v0.50 — primera lectura GPR 2D

La v0.49 RC1 se conserva como distribución independiente. El alcance de radar fue ampliado por el usuario después de esa entrega. Se mantiene X01 en la matriz y se registra cobertura parcial. El resto del desarrollo sigue hoja_ruta_radar_2d.md.

## Abrir Cipreses

Desde File > Open File seleccionar el TXT original y usar Use Cipreses 2024 settings. El botón establece 1024 muestras, intervalo de 12,5 ns y GPS geográfico WGS 84. No asigna velocidad, tiempo cero corregido ni datum vertical. Los valores son específicos de esta campaña. En otros archivos hay que verificar la configuración. El informe identifica la antena de 10 MHz y la proyección de trabajo EPSG 32719. La lectura conserva latitud y longitud nativas, sin sustituirlas por las filas del CSV.

El lector interpreta cada grupo de ocho dígitos hexadecimales como una palabra con signo de 32 bits. Usa Float64 para representar exactamente todos los enteros y NaN para muestras ausentes. Los identificadores cuentan las marcas TRAZA desde uno, incluso si dos comparten línea. El tiempo del instrumento se conserva en segundos del día sin asignar zona horaria.

El perfil A1 tiene 1002 registros en el TXT frente a 1000 trazas informadas. Se conservan cuatro registros concatenados y cinco trazas parciales, con 968, 742, 504, 447 y 505 muestras en los registros 326, 631, 963, 980 y 1001 respectivamente. El CSV no se vincula automáticamente. El visor indica el tiempo instrumental en ns. La paleta inicial es divergente. El procesamiento específico, picking de radar, profundidad y radar aéreo se reservan para sus hitos.

## Reproducción

Definir ECHODZPRO_GPR_TXT con la ruta del TXT original y ejecutar pytest tests/test_gpr_050.py. El comando EchoDZPRO.exe --decode-gpr archivo.txt 1024 12.5 proporciona un informe JSON. El lector funciona en memoria con presupuesto limitado y rechaza la geometría si obliga a truncar palabras completas. Los datos privados no forman parte del ZIP.

El cambio adicional de coordenadas de sísmica está documentado en orientacion_reflex_049.md. No cambia las amplitudes ni el orden de trazas. Se ejecutaron 881 pruebas en Windows antes de incorporar GPR.

## Resultados de entrega

Windows x64, Python 3.13.5, Qt nativo, PyInstaller 6.12.0. La primera prueba de cierre de la ventana temporal quedó esperando descarte. Se corrigió la limpieza del fixture, sin cambiar la confirmación de la aplicación. La regresión definitiva terminó con 885 aprobadas, cero fallidas y cero omitidas en 229,23 s. Se compararon las 1 024 094 muestras válidas de A1 con una conversión entera independiente. La apertura gráfica, el eje en ns y el guardado y reapertura se verificaron sobre el código fuente.

El ZIP Windows contiene 1027 archivos, 151371314 bytes y SHA-256 893ecd0e3bb91c54c700cb79dd5d3b8ac704e89cab081c56f5e8de50f550f9b1. Tras verificar CRC y extraer en una ruta con espacios, pasó Demo050/Comprobar.bat, incluido el radar artificial de 128 trazas. La traza 41 conserva 650 muestras. Se compararon resúmenes JSON y hashes de entrada para Cipreses, Dickson TXT y tres RSD con el ejecutable y el lanzador de fuentes. No se ha repetido la prueba en otro equipo para esta versión. Este apartado se incorporó a la distribución de fuentes después de la compilación.
