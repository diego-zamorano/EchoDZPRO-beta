# Inventario acotado de VTK en hilos del visor 3D

Inspección estática del código local; no demuestra por sí sola una condición de carrera ni identifica la causa del fallo WGL. La mayoría de las tareas entregan su resultado a un callback en GUI y tienen cancelación cooperativa. Las operaciones nativas individuales de VTK no siempre son interrumpibles.

| Hilo | Trabajo realizado en ese hilo | Objetos o llamadas VTK |
|---|---|---|
| `TerrainThread` | Lectura/descarga del DEM o imagen y construcción de la representación | `build_terrain_actors`: puntos, celdas, `vtkPolyData`, mappers y actores; los actores pasan después al GUI. |
| `BasemapThread` | Descarga/preparación del plano satelital | La misma construcción VTK de terreno, bajo `_capture_lock`; ese candado evita solapamiento con la copia del framebuffer, pero no demuestra que bloquee todas las llamadas `Render()` del visor. |
| `AirborneTerrainThread` | Intersección y alineación de la cortina con el DEM | `vtkStaticCellLocator`, malla e identificadores VTK en el cálculo; después construye el actor y lo retorna a GUI. |
| `SurfaceThread` | Interpolación de horizontes con SciPy y construcción de su representación | Construye malla, mapper y actor VTK con `build_terrain_actors`; el actor pasa a GUI. |
| `CurtainClipThread` | Recorte vertical de una copia de la malla | `vtkPlane`, `vtkClipPolyData`, `vtkPolyData.DeepCopy` y conversión de arrays. El actor y la fila se conservan como referencias del trabajo, aunque `run()` utiliza la copia de datos. |
| `ExportThread` | Escritura VTP o archivo de escena y lectura de verificación | El snapshot se copia inicialmente en GUI, pero el hilo accede a `vtkPolyData`, crea `vtkXMLPolyDataWriter` y `vtkXMLPolyDataReader` y lee sus resultados. |
| `ImportThread` | Apertura de una escena en el proceso del visor | `load_scene` usa `vtkXMLPolyDataReader`, accede a atributos y crea copias `vtkPolyData`; el GUI construye otra ventana con esos resultados. |
| `SectionThread` | Muestreo de secciones de superficies | `sample_section` construye puntos, celdas, `vtkPolyData`, `vtkStaticCellLocator` y `vtkIdList`. |
| `Loader` de `archive_viewer.run_archive` | Apertura inicial de escena guardada | El mismo `load_scene` con lector y copias VTK, pero en el proceso independiente del visor de archivo. |

`SurfaceGridThread` usa NumPy, rasterio y pyproj en los archivos revisados, sin llamadas VTK explícitas en su trabajo; el snapshot de malla se obtiene previamente en GUI. `SceneBuildThread` vive en el proceso principal y construye el payload con NumPy y los lectores/procesadores; no se encontraron llamadas VTK explícitas en las rutas 3D revisadas. No se afirma que todas sus dependencias transitivas hayan sido auditadas.

## Siguiente A/B mínimo propuesto

Usar ventanas sintéticas, sin red ni archivos originales, con diez o más ciclos por caso, cada caso en un proceso limpio y sin pruebas gráficas paralelas. Mantener constantes geometría, número de renders, callback/cancelación, cierre, entorno y retardo; comprobar el resultado de cada operación antes de crear la ventana siguiente. Registrar versión VTK/Qt/controlador, proveedor OpenGL, orden de operaciones, hilo de creación y destrucción, cuentas de handles, error WGL, tiempo y archivos temporales. No contabilizar una caída nativa como prueba aprobada.

1. **Control:** crear y cerrar el visor con la misma geometría, sin alineación ni exportación. Conservar un QThread ficticio que emita `finished` para mantener la secuencia Qt comparable.
2. **Cálculo:** ejecutar alineación NumPy sin VTK en QThread, construir su actor solo en GUI y terminar sin exportar; comparar con la alineación VTK original en QThread. Verificar caras, huecos y cancelación antes del cierre.
3. **Asignación:** con el mismo resultado NumPy previamente calculado, crear y destruir puntos/malla/mapper/actor en QThread frente a GUI; separar el caso que entrega el actor a GUI del que lo destruye en el mismo hilo. No exportar.
4. **Serialización:** partiendo de la misma instantánea VTK creada en GUI, ejecutar en QThread: a) un trabajo ficticio sin tocar la instantánea, b) solo lectura de arrays y c) escritor/lector XML VTK. Después probar cada operación en GUI o proceso hijo, conservando la misma secuencia de renders. El proceso hijo no es un control suficiente si el QThread del padre aún accede a VTK.
5. **Interacción:** combinar únicamente las variantes que individualmente hayan terminado y comparar con el flujo real alineación + exportación. Repetir la variante problemática y su control en orden alternado antes de atribuir causalidad.

El prototipo NumPy y el exportador hijo siguen desconectados de producción. En pruebas previas ambos juntos aún reprodujeron WGL/AV, aunque las variantes de prueba diferían también en temporización y rutas de trabajo. El traslado síncrono de todo el trabajo al GUI no es una corrección aceptable de fluidez.
