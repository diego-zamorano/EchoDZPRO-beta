# Plan de integración: visibilidad independiente de tracks 3D

## Alcance y estado

`track_visibility.TrackVisibility` conserva una preferencia por `entry_id` y una autorización de marco por separado. `navigation_frame_policy.navigation_frame_policy` devuelve un permiso, si el actor puede seleccionarse para medir, un identificador de marco y un aviso. Estos componentes están integrados en `worker.py`; el plan siguiente conserva los criterios de integración y no constituye por sí mismo una validación completa. La política supone que el host ya validó la escena y que facilita todos los datums de capas realmente visibles, no sólo los del elemento pulsado. No valida por sí sola una transformación de datum ni convierte coordenadas.

Sin terreno/agua, las cortinas sísmicas y la navegación comparten el plano relativo existente. Para superponer tracks sobre SideVu, sonar o radar instrumentales, la política permite únicamente una indicación **horizontal simbólica** en el plano arbitrario y exige que los actores de Navigation sean **no seleccionables**; el aviso debe dejar claro que no se ha establecido altura común ni distancias 3D entre capas. Si hay terreno o agua, requiere elevación y procedencia explícitas para navegación y datums declarados e iguales. Las vistas instrumentales o el fondo relativo no pueden adquirir un datum mediante una etiqueta: deben continuar ocultos o pasar por una conversión/colocación científicamente validada. SideVu o GPR solo pueden coexistir con terreno cuando el host demuestra su colocación documentada con el mismo datum.

## Contrato y flujo

1. Una vez creado el árbol y aplicada la selección inicial de marcos, construir un registro `entry_id -> (row, actor, recording_id, pickable_original)`. Tomar `recording_id` del track del payload validado; la metadata de Navigation actualmente solo guarda `entry_id`. Nunca asociar por nombre ni asumir que diferentes canales comparten la misma serie GPS. Ambos lados SideVu que comparten el mismo `entry_id` corresponden al mismo track representante. Ante filas legacy sin `entry_id`, no ofrecer el nuevo comando de asociación; mantener su comportamiento anterior sin inventar identidad.
2. Inicializar `TrackVisibility` con el estado efectivo de cada fila *después* de la selección inicial de marco. Así un RSD que abre con Navigation oculta no gana tracks inesperados. Guardar `requested` independientemente de `frame_allowed`; no derivar la preferencia de la casilla tras una ocultación programática.
3. `reconcile_tracks()` obtiene los **actores realmente visibles**, excluye Navigation, textos y medidas, convierte el contexto a la política pura y aplica `state.visible = requested and allowed`. El host debe capturar explícitamente los datums por cada actor absoluto visible; si el datum del DEM no está documentado en forma comparable, pasar `None` y mantener bloqueado. `VerticalPlacement.reference`, altura y procedencia solo representan el plano uniforme declarado, no alturas por ping. La política no debe deducir datum leyendo palabras de una cadena o suponiendo que un CRS horizontal determina el vertical.

```text
for nav in navigation_records:
    decision = navigation_frame_policy(entry_id=nav.entry_id,
        visible_groups=groups_of_visible_non_navigation_actors,
        placement=validated_navigation_placement_or_none,
        terrain_datum=documented_terrain_datum_or_none,
        water_datum=documented_water_datum_or_none,
        placed_layer_datums=all_visible_placed_layer_datums)
    state = preferences.set_frame_allowed(nav.entry_id, decision.allowed)
    nav.row.setCheckState(checked if state.visible else unchecked)  # señales bloqueadas
    nav.actor.SetVisibility(state.visible)
    nav.actor.SetPickable(nav.pickable_original and state.visible and decision.pickable)
    nav.row.setToolTip(reason_and_requested_state)
```

Cuando la preferencia sea visible pero el marco no lo permita, dejar la fila sin marcar y explicar que sigue solicitada pero bloqueada; no afirmar que se muestra. El menú debe permitir cancelar esa preferencia pendiente y solicitarla de nuevo, con mensaje de estado cuando siga bloqueada. Tras cambiar un marco se reevalúa y restaura solo si `requested` seguía activado. Los mensajes son avisos de visualización, no una declaración de datum para el resto de la escena.

## Puntos de conexión en `worker.py`

- `change_visibility`: interceptar eventos de hijos/categoría Navigation antes de la rama general. Un clic de Navigation actualiza `requested` y llama a `reconcile_tracks()` bajo `QSignalBlocker`; no llamar al callback general, ya que actualmente oculta cortinas de sonar/radar/SideVu y borra mediciones. Para todas las demás capas, conservar las reglas existentes y llamar a `reconcile_tracks()` **después** de aplicar las exclusiones y la visibilidad efectiva; esas ocultaciones programáticas no deben cambiar `requested`.
- Menú contextual de una cortina: resolver `entry_id` exacto con `TrackVisibility.resolve_layer`. Con el `recording_id` de RSD, rechazar discordancias; una fila SideVu sólo resuelve su track representante verificado. `Hide/Show track` altera exclusivamente la preferencia del track vinculado, sin cambiar la cortina, su opacidad, cámara, selección activa ni datos. Para grupos, actualizar atómicamente solo las identidades resueltas, sin fallar a medias si falta una; no emparejar por nombre. Los checks Navigation siguen accesibles por separado.
- `apply_vertical_placement`, `apply_sidevu_placement`, `install_terrain` y cualquier sustitución/eliminación de terreno: invocar la reconciliación después de actualizar posiciones, estado del datum y visibilidad de capas. Una asignación de dato incompleta, datum desconocido, reemplazo de DEM o conflicto con agua bloquea el track sin olvidar su preferencia. Si la lógica de terreno usa un texto descriptivo como `EGM2008 geoid (metres)`, se necesita un identificador de datum explícito validado: no comparar ni extraer siglas por heurística.
- `set_exaggeration`: conservar transformaciones previas de Navigation y ejecutar reconciliación sin modificar `requested`. La altura mostrada debe ser `height_m * VE` bajo el contrato actual; no modificar vértices de la adquisición. No duplicar el desplazamiento ni permitir que un track simbólico se vuelva seleccionable al cambiar VE.
- Mediciones y selección: navegación simbólica usa `PickableOff()` y nunca se entrega como marco `relative-scene` a `frame_for`; así no se puede medir entre un track arbitrario y sonar/SideVu/radar. Al volver a un marco documentado, restaurar el valor de selección original del actor, no forzarlo a `True` si otra herramienta lo deshabilitó. La acción de visibilidad no debe borrar mediciones completas de cortinas no modificadas; una medición parcial ligada a un track ocultado necesita invalidación específica antes de cambiar su `Pickable`, sin borrar las demás. La selección de perfil/cursor debe seguir enlazada a `entry_id`, nunca al nombre o posición aproximada.
- Cierre/reapertura retenidos: mantener el controlador dentro de la instancia `SceneDialog`; no recrearlo al ocultar/mostrar. Al sustituir la escena o importarla desde ZIP, las identidades y marcos deben validarse de nuevo; no prometer persistencia entre proyectos sin un esquema explícito. La exportación debe reflejar visibilidad efectiva y describir el carácter simbólico del track; no exportar una posición arbitraria como elevación real.

## Pruebas necesarias antes de activarlo

1. Pruebas puras ya disponibles: separación entre preferencia y marco, múltiples RSD, SideVu con ambas bandas y `entry_id` único, ausencia de identidad, transiciones de terreno/agua/datums, radar y cancelación de asociaciones ambiguas.
2. VTK con dos RSD y sísmica: ejecutar Hide/Show en cortina y categoría; comprobar que visibilidad y opacidad de todas las cortinas permanecen idénticas, que la cámara no cambia y que solo cambia el track exacto. Verificar grupo parcialmente bloqueado y cancelación/retención de preferencias.
3. Cambiar entre sonar, SideVu, radar, DEM desconocido, DEM con colocación documentada y agua; verificar aviso, `GetPickable`, posición/VE, rechazo de medidas intermarco, retorno al marco anterior y preservación de preferencias. Repetir cierre/reapertura y selección de canal activo.
4. Repetir con archivos completos reales y medir fluidez; comprobar exportación y lectura de vuelta de escena, incluyendo texto de referencia y transformaciones, conservación de hashes y ausencia de actores o trabajos vivos tras el cierre. Repetir en el portable maximizado: aprobar pruebas sintéticas o solo mostrar el árbol no sustituye esta verificación.
