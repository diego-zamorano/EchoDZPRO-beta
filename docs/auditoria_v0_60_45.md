# EchoDZPRO 0.60.45 — superficies 3D experimentales

La triangulación rechaza caras con una arista entre vértices no compartidos y
no consecutivos de una misma línea. Reduce algunos atajos en perfiles curvos;
las intersecciones compartidas quedan exceptuadas y pueden existir otros
triángulos no sustentados. El resultado sigue siendo una interpolación visual,
no una medición ni una interpretación geológica validada.

Se ejecutaron 28 pruebas de superficies, interfaz y fondo registrado con VTK,
dos RSD reales y un picking sísmico manual. Las cotas utilizadas para combinar
los RSD y la segunda línea de referencia sísmica fueron sintéticas. Otras 23
pruebas de interfaz, exportación y reapertura incluyeron un caso sintético de
perfil curvo que conserva la geometría restringida y su procedencia. Ambos
conjuntos aprobaron; comparten algunas pruebas. No se ha validado una superficie
batimétrica ni geológica real a partir de perfiles independientes.
