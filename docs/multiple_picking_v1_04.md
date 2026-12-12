# Multiple Picking — contrato v1.04

## Referencia y alcance
Se revisaron `multiPicking398.m`, `rsdMultiPicking3100.m`, `rsdMultiPickingTest3100.m` y `readBubblesTXTSeismic.m` de MATLAB v3.122. Se trasladan las invariantes del catálogo, no la interfaz ni la interpolación de anclas. No se ejecutó MATLAB.

## Decisiones
- Catálogo ligado a un Profile original inmutable, fuente SHA-256, stream y registro. Un solo valor por TraceKey y horizonte. No se reasignan claves por posición visual.
- Identificadores crecientes sin reutilización, nombres y colores separados de ID, selección independiente de revisión de datos. Al eliminar el último horizonte se rechaza la operación.
- Roles estructurales: `bathymetry` para P1 RSD; `horizon` para los demás. P1 sísmico no tiene rol batimétrico. P1 RSD no puede eliminarse, cambiar de rol ni editarse/borrarse por la ruta genérica; `edit_bottom` permite interpretación o borrado explícito respetando candado. Nombre, color y visibilidad son configurables.
- SideVu no puede instanciar catálogo. No confundir proyección en planta con picking.
- Coordenadas canónicas: ms TWT sísmico y m profundidad RSD. Requiere eje físico explícito. No inventa velocidades, rangos, profundidades ni CRS.
- Pick continuo finito no negativo; acepta muestra válida o intervalo entre dos muestras válidas consecutivas; no cruza NoData ni huecos de eje. No interpola amplitudes ni horizontes. La incertidumbre opcional usa la misma unidad.
- Cada Pick almacena procedencia manual/interpolated/smart/automatic/imported. Estas etiquetas no implementan los respectivos algoritmos. `None` borra un punto; ausencia se proyecta como NaN y procedencia None. Incertidumbre desconocida también NaN.
- Ediciones por lotes devuelven nuevo catálogo; error no publica estado parcial. Los arrays fuente se comparten, no se copian al editar. Se copia el diccionario del horizonte modificado; no es todavía historial acotado. Para muchos puntos usar lotes.
- `project` permite subsets/reordenamientos de la misma fuente y modalidad con igual eje físico y referencia, rechaza trazas desconocidas; proyecta picks originales, sin reinterpretarlos por máscaras de un producto derivado.
- Limitaciones: eje de muestras común a todas las trazas; geometría RSD variable por ping requiere integración en v1.11/v1.17. Un catálogo por Profile original; Merge multifuente y persistencia se abordan en hitos posteriores. Undo/Redo, picking manual gráfico, Smart Picking, interpolación y picking automático no implementados en v1.04.
