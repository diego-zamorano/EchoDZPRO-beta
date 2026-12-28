# v0.60.3 — Desarrollo experimental del visor 3D

Se agregan superficies trianguladas a partir de horizontes sísmicos elegidos, con referencia vertical confirmada por el usuario, distancia máxima de conexión y procedencia. Los horizontes con huecos conocidos se rechazan para esta operación; el resultado no acredita la ausencia de otros vacíos sin muestrear y no sustituye una interpretación. Se agregan horizontes de GPR y del fondo registrado Traditional/ClearVu, en el marco de su respectiva cortina, y cortinas GPR con procesamiento reversible existente.

El menú contextual del árbol exporta una capa a VTP en coordenadas nativas locales, sin colocación vertical visual ni exageración. Incluye metadatos de CRS, referencia y procedencia; verifica la lectura y reemplaza el archivo solo al completar la operación. Los pasos internos de VTK y de triangulación no siempre son interrumpibles de inmediato. La exportación aún no guarda una escena 3D completa.

Pruebas: 152 pruebas 3D aprobadas con VTK y RSD, sísmica, GPR y radar aéreo reales configurados; además pasó una prueba adicional del fondo RSD y cortina en el mismo marco, verificando el hash del original. Regresión 2D seleccionada: 71 aprobadas y 3 omitidas por falta de datos de referencia configurados. En este ciclo no se ejecutó la batería 2D completa. La ejecución 3D mostró una advertencia de desconexión de señal de pyqtgraph al finalizar.

El visor sigue siendo experimental. Quedan por validar científicamente las superficies con más datos, implementar cortinas procesadas para otras modalidades, referencias y alineación física del radar aéreo, selección de picking para SideVu, exportación de escenas, y verificar más casos reales y uso en un equipo Windows independiente. No se declara completado ni estable el visor 3D.

El ejecutable empaquetado abrió y cerró una escena sintética multiformato y la verificación portátil pasó en el equipo de desarrollo; no equivale a una prueba en otro PC.
