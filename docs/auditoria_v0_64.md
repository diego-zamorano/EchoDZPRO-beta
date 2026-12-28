# Auditoría v0.64

Processing → Cut vertical range conserva exclusivamente los centros de muestra entre los límites inclusivos de tiempo instrumental. Crea un SEG-Y nuevo con procesamiento visible incorporado, sin editar la adquisición, e importa el perfil generado si se solicita. Conserva posiciones, máscaras y tiempo original; no traslada la pila editable, anotaciones ni waypoints. Pickings fuera del rango o sin soporte se omiten y se informa la cantidad. Se escribe procedencia SHA en .verticalcrop.json y, si existen picks, .epick; mantener junto al SEG-Y.

Los SEG-Y sísmicos con inicio fraccionario en milisegundos no se exportan por limitación del formato compatible, y se rechazan retardos por traza SEG-Y/ReflexW no validados. No se redondea el tiempo. Las muestras sísmicas deben representarse exactamente como Float32; radar usa Float64. Otros lectores de SEG-Y pueden no representar la máscara NoData.

Validación real: TXT sísmico de Todos los Santos con FFT 100–700 Hz, corte 0–400 ms, 3.201 muestras, exportación y lectura de vuelta; fuente SHA intacta. GPR Cipreses, 0–4.000 ns, 321 muestras × 1.002 trazas, exportación y relectura con fuente SHA intacta. Regresión conjunta 174 aprobadas; ejecución dirigida posterior 23 aprobadas tras agregar protección de sidecars, con pruebas compartidas. No se probó en otro equipo.
