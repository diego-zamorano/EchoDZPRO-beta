# Investigación de contextos OpenGL y exportación 3D

## Evidencia en Windows local

Con PySide6, VTK y la GPU AMD del equipo local, la ejecución repetida en un mismo proceso de las pruebas de superficie y alineación de terreno reprodujo un error WGL al crear un contexto temporal, seguido de una violación de acceso. En una ejecución reducida con ambos módulos ocurrió durante la segunda vuelta; otra ejecución con solo el módulo de alineación lo reprodujo durante la sexta. Los mismos tests de alineación pasan ejecutados por separado. Una serie independiente de 120 aperturas y cierres sin trabajos de superficie o terreno también pasó; no demuestra estabilidad de los demás flujos.

En los experimentos siguientes, un mismo test realiza alineación real, crea y utiliza una capa de agua, solicita exportación y cierra el visor; cada repetición abre un visor nuevo en el mismo proceso. Los cambios de exportación fueron sustituciones temporales de prueba, no cambios de producción:

- Exportación completa real desde el QThread existente: fallo WGL y violación de acceso al comenzar la sexta repetición.
- Sustituir toda la exportación por un ZIP simulado: 10 repeticiones aprobadas.
- Conservar la preparación VTK de instantáneas y el QThread, pero sustituir el escritor/lector de escena por un ZIP simulado: 10 aprobadas.
- Ejecutar la exportación real en el hilo principal como experimento: 10 aprobadas. No es una solución aceptable porque una exportación grande bloquearía la interfaz.
- Invocar `vtkCommunicator.MarshalDataObject` en el QThread, sustituyendo el resto del escritor: se reprodujo la violación de acceso. Por tanto, no se ha validado como método de transporte para un proceso hijo.

También fallaron las pruebas experimentales que desconectaban el filtro de captura, eliminaban observadores del interactor o añadían una pausa de un segundo después de cerrar. Las pruebas anteriores con liberación diferida de objetos Qt y recolección forzada tampoco corrigieron el fallo. Estos resultados son indicios de una interacción dependiente del hilo y de operaciones de serialización VTK; no identifican una causa exacta en VTK, Qt o el controlador gráfico, ni justifican generalizar el comportamiento a otras GPU.

## Diseño pendiente: exportación aislada

Una posible solución es que un proceso hijo independiente reconstruya las geometrías y ejecute allí la escritura y verificación VTK, manteniendo en el visor un trabajador cancelable. Para que el proceso hijo no reciba objetos Python ejecutables, el transporte debe usar un formato acotado sin pickle: manifiesto JSON y archivos binarios de arreglos con tipos, dimensiones y límites validados, dentro de un directorio temporal privado. El destino debe sustituirse atómicamente solo tras terminar y verificar la exportación; cancelar o fallar debe cerrar el hijo, limpiar su directorio privado y conservar cualquier archivo previo. Debe funcionar tanto en Python como en el ejecutable Windows empaquetado.

Antes de integrar ese diseño se requiere demostrar ida y vuelta fiel de `vtkPolyData`: puntos, vértices, líneas, polígonos y tiras; conectividad y tipos numéricos; arreglos de puntos, celdas y campos; atributos activos y coordenadas UV; cadenas y metadatos; texturas, rangos, paletas, transformaciones, visibilidad y referencias. Hay que comprobar límites de memoria y disco, grandes escenas, campos no compatibles, cancelación y lectura de vuelta con el importador existente. Cualquier tipo que no se pueda transportar fielmente debe rechazarse explícitamente, no perderse. La serialización y sus pruebas no deben alterar las adquisiciones.

Se ha iniciado un prototipo aislado de transporte de `vtkPolyData`, descrito en `prototipo_transporte_polydata_06072.md`. El proceso hijo aún no está integrado en el portable ni se ha validado el transporte para producción; la exportación actual no se ha cambiado. El visor sigue siendo experimental; un test aislado aprobado no elimina el fallo acumulativo observado.

## A/B posterior: prototipo de proceso hijo

Se preparó un prototipo aislado con transporte de geometría sin pickle y un proceso hijo que ejecuta el escritor y lector XML VTK. Con un parche temporal de pruebas que sustituía la exportación de escena de `ExportThread` por dicho prototipo, las dos primeras repeticiones de alineación y exportación terminaron; al iniciar el tercer visor se reprodujeron el error de contexto WGL y la violación de acceso. El transporte no evita por tanto el fallo observado y no debe integrarse como corrección.

En ese A/B el proceso padre seguía ejecutando operaciones VTK en otros hilos: el `AirborneTerrainThread` construía un actor VTK, y el `ExportThread` consultaba los `vtkPolyData` copiados y sus arrays mediante métodos VTK y `vtk_to_numpy` para preparar el transporte. La escritura y lectura XML VTK se ejecutaban en el proceso hijo. En una segunda comparación se eliminó el hijo y solo se prepararon los arrays en `ExportThread`, sustituyendo la exportación por un ZIP simulado: volvió a aparecer WGL/AV al iniciar el tercer visor. Por contraste, diez repeticiones con el mismo `ExportThread` pero sin preparación de arrays y con escritor simulado pasaron. Estas pruebas no aíslan una llamada VTK individual ni prueban una causa única; siguen existiendo otros hilos y operaciones VTK en la secuencia.

El módulo experimental `isolated_scene_export.py` no está conectado al visor ni admite aún su ejecución desde el portable. La regresión CPU aislada de este módulo y del transporte de `vtkPolyData` aprobó 38 pruebas que cubren datos, texturas, metadatos, cancelación, conservación del destino y entrada alterada. No se ha probado fidelidad de todos los tipos y escenas, ni inmunidad a cambios concurrentes hostiles en el directorio temporal. La exportación de producción permanece sin cambios.

## A/B: alineación sin VTK y trabajo exclusivo en GUI/hijo

En una comparación temporal, construir el actor de alineación y preparar el transporte en el hilo GUI, dejando que un QThread solo lanzara el exportador hijo, completó diez ciclos. Mantener la construcción VTK del actor en `AirborneTerrainThread` y preparar solo el transporte en GUI falló al abrir el quinto visor. Mover temporalmente toda la alineación al hilo GUI, con el exportador VTK original en QThread, completó diez ciclos. Estas corridas son pequeñas y los cambios no son aceptables como solución directa: pueden bloquear la interfaz y no aíslan una causa única.

Se probó después un prototipo de cálculo de alineación sin VTK en QThread, con el actor construido exclusivamente en el callback GUI. Con exportación original, se reprodujo WGL/AV al abrir el cuarto visor. Añadir transporte preparado en GUI y exportación en un proceso hijo, de modo que el trabajador de exportación solo realizara E/S y espera, también falló al abrir el tercer visor. El transporte pequeño de esa prueba tardó 59–66 ms en GUI, por lo que tampoco demuestra fluidez para escenas grandes. El diseño sigue sin ser una corrección validada; los prototipos permanecen aislados y no se ha cambiado el flujo de exportación de producción.
