# v0.60.5 — Exportación experimental de escena 3D

El visor incorpora **Export scene**, que crea un ZIP de intercambio con una malla VTP independiente por parte de cada capa, incluidas las ocultas. Conserva las coordenadas locales originales sin exageración ni traslación, y documenta por separado referencias, procedencia, matrices visuales, opacidad, paleta y cámara. El color satelital muestreado en los vértices del terreno se conserva en la matriz `ImageryRGBA`.

La malla es una vista reducida, no una copia científica completa de los datos. Las referencias verticales diferentes no se homogeneizan. El archivo no puede reabrirse como proyecto editable de EchoDZPRO; está destinado a intercambio y lectura externa de las mallas. El dibujo y matrices están descritos en el manifiesto y su aplicación depende del programa receptor. La imagen satelital no es un ortofoto completo.

La escritura es transaccional: verifica las mallas, los atributos, el manifiesto y los hashes antes de reemplazar el destino. La cancelación respeta el archivo previo antes del reemplazo; la copia inicial y cada operación VTK individual no se interrumpen inmediatamente. Se aplican límites de memoria y espacio.

El visor sigue siendo experimental. Permanecen pendientes una reapertura nativa de escenas, validación de superficies, definición física del radar aéreo, selección de picking para SideVu y pruebas adicionales de datos y equipos independientes.

Validación: 157 pruebas 3D aprobadas con VTK y datos reales configurados; se verificaron lectura de vuelta, referencias separadas, cancelación y colores de terreno. La regresión 2D seleccionada registró 79 aprobadas y una omisión por el ZIP histórico no configurado. El ejecutable empaquetado incluyó los módulos de exportación, abrió y cerró una escena sintética y pasó la verificación portátil en el equipo de desarrollo. La nueva exportación no se ha probado interactivamente desde el ejecutable empaquetado ni en otro equipo.
