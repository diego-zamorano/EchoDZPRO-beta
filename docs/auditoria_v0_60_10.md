# v0.60.10 — Navegación de cámara y comprobación de picking manual

El visor 3D y las instantáneas reabiertas incorporan vistas superior, a lo largo de +Y y desde +X, y un marcador de cámara que dura mientras la ventana permanezca abierta. Reset camera recupera la orientación inicial de forma repetible; anteriormente podía acumular rotación al pulsarlo varias veces. Las opciones de cámara no modifican las coordenadas ni los datos originales.

Se identificó el perfil correspondiente al picking manual cuyo nombre resultaba engañoso: `Dickson2018-11-21_17-29-46to18-20-09_cut2.txt`. Su identidad coincide con `Dickson_2018-11-21_18-36-55to18-53-42_merged_cut2_P1.epick`; no se renombró ni modificó ningún archivo. El picking real se proyectó a 3D y se contrastaron alturas calculadas y hashes. La superficie de prueba utilizó una segunda línea desplazada sintéticamente, por lo que no constituye validación geológica entre perfiles independientes.

El visor y las superficies siguen siendo experimentales; falta validar una superficie con varios horizontes reales independientes, la referencia física aérea y más casos y equipos.

Validación: 178 pruebas 3D aprobadas con VTK y datos reales configurados; incluyen controles de cámara, repetición de reset y picking manual coincidente. La regresión 2D seleccionada registró 101 aprobadas y una omisión por ZIP histórico no configurado. El ejecutable empaquetado abrió una escena sintética y pasó la verificación portátil en este equipo; los nuevos controles no se probaron interactivamente en el ejecutable ni en otro PC. Pyqtgraph emitió una advertencia de desconexión de señal al finalizar las pruebas.
