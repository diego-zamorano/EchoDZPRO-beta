# v0.60.82 — etiquetas de modalidades RSD en 3D

Las modalidades visibles de una misma grabación RSD identificada que usan el mismo nombre comparten una etiqueta en pantalla. Dos archivos diferentes no se agrupan por tener el mismo nombre. Al ocultar la etiqueta de una modalidad, la otra puede mostrarse; un alias local distinto se conserva como etiqueta independiente. La identidad y los datos originales no se alteran.

Se ejecutaron 21 pruebas de etiquetas, visibilidad de modos y tracks: una prueba adicional con datos reales se omitió en ese conjunto. Esta última se ejecutó separadamente con dos RSD reales y 256 trazas por canal y pasó, incluyendo hashes de los originales. Una escena mixta con 32 trazas por archivo de RSD, sísmica, GPR terrestre y radar aéreo también pasó la prueba de referencias incompatibles, conmutación, exportación y lectura de vuelta. Esa prueba usa VTK desde Python, no acredita la interfaz del ejecutable distribuido ni una referencia vertical física común.

Sigue pendiente validar exhaustivamente el visor, la estabilidad prolongada, las referencias verticales y la integración incremental de SideVu. El desplazamiento vertical individual sigue como prototipo. El visor es experimental.
