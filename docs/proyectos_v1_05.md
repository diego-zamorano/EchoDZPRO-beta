# Projects and Undo/Redo — v1.05

## Contrato
- `Entry`: identificador local de perfil, ruta de archivo original, Profile inmutable, PickingCatalog asociado (ninguno en SideVu).
- `Project`: conjunto de perfiles y perfil activo; cada catálogo tiene su propio History. Cambiar de perfil no crea comandos.
- `History.apply(label, operation)`: la función de confianza debe ser pura respecto de otros estados; devuelve un catálogo nuevo para el mismo objeto Profile, o el mismo catálogo si no hay cambio. Se rechazan reentradas y operaciones que excedan el presupuesto. Undo/Redo devuelve snapshots exactos; una nueva edición elimina redo, mientras errores y no-ops lo conservan.
- Límites por perfil: 100 comandos y 64 MiB de coste lógico estimado por defecto. Se cuenta cada snapshot por separado, incluso si comparte objetos; amplitudes originales no se duplican. Se eliminan comandos más antiguos si se supera el presupuesto. No es un límite exacto de RSS ni de memoria temporal de la operación.
- El historial existe únicamente durante la sesión. Al abrir un proyecto empieza vacío. No hay Undo/Redo global, autosave ni recuperación de proceso abrupto en este hito.

## Manifiesto `.echo`, esquema 1
JSON UTF-8, sin pickle, sin código embebido; campos estrictos y claves únicas. Guarda perfil activo, orden de perfiles, rutas relativas cuando es posible, identidad SHA-256/stream, modalidad y huella del perfil científico (amplitudes, máscara, IDs, ejes, unidades, referencias y coordenadas). Guarda horizontes con identificadores, roles, nombre, color, visibilidad, bloqueo, revisiones, procedencia, incertidumbre y valores por registro original. Los huecos se representan por ausencia de pick. No guarda amplitudes, máscaras ni coordenadas duplicadas; son reconstruidas por el lector de origen y verificadas por fingerprint.

`save_project` verifica los originales, rechaza destino igual al original incluso por hardlink, y escribe en un temporal de la misma carpeta con flush/fsync antes de os.replace. Limpia el temporal en errores manejados. La carpeta debe existir. No garantiza durabilidad ante cortes eléctricos (no fsync de directorio), ni recuperación de un temporal tras caída abrupta. No soporta escritores concurrentes sobre un mismo proyecto; último escritor gana. Mantener fuentes sin modificación durante operaciones.

`load_project(path, loader, relocations={sha256: path})` exige lector de confianza suministrado por el programa, nunca por el manifiesto. Comprueba hash antes y después de leer, fingerprint, modalidad, stream, IDs y catálogo (incluida validez de muestras). Una fuente reubicada solo se acepta si coincide el hash. Si falta cualquier fuente o no coincide, no devuelve un proyecto parcial. Límite de manifiesto: 64 MiB en disco, no límite global de RAM. Los proyectos referencian archivos locales, por tanto abrir solo manifiestos de confianza. No se ha implementado búsqueda automática de archivos, migración de esquemas futuros, almacenamiento multiparte DAT+CSV ni lectura de proyectos MATLAB.

## Referencia funcional
`projectCapture368.m` conserva metadatos y referencias a disco; `projectWrite368.m` prepara archivo temporal antes de reemplazar destino; `projectMultiPicking3106.m` valida la asociación de picking antes de reubicar. `sonarUndoPush244.m` limita a 100 snapshots y `sonarHistoryStep245.m` traslada snapshots entre pilas locales. Se mantienen estos principios, con formato JSON e identidad por contenido propios de Python. `projectStartRecovery368.m` es referencia para recuperación automática futura, no portada aquí.

## Límites de integración
No hay lector de producción, menú de proyecto ni atajos Ctrl+Z/Ctrl+Shift+Z aún. Las operaciones reversibles actuales son del catálogo de picking. Cut/Merge, filtros, anotaciones, control de calidad y vista se incorporarán en hitos respectivos. P1 protegido y bloqueo de SideVu se validan al restaurar. No se asigna CRS ni se modifica fuente. Qt pendiente desde v1.01.
