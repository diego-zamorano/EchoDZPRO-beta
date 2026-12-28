# EchoDZPRO 0.60.46 — orientación 3D experimental

El visor de escenas activas y el de escenas guardadas incorporan un indicador
de direcciones X/Y/Z que sigue la cámara y se puede ocultar. Es un elemento
visual sin interacción ni geometría de proyecto; Z no implica cota, profundidad
ni datum. Se desactiva antes de cerrar el componente VTK.

Se ejecutaron 30 pruebas de cámara, medición, selección, captura, exportación y
reapertura, incluyendo navegación de un RSD y un TXT sísmico reales. Todas
aprobaron. En el TXT se observaron trazas consecutivas con coordenadas GPS
idénticas: el selector sigue rechazando la posición ambigua y la prueba busca
además un punto inequívoco. No se modificaron los archivos originales.

El indicador no valida el marco vertical ni constituye paridad visual completa
con SonarDZPRO. Las limitaciones científicas de las versiones previas siguen
vigentes.
