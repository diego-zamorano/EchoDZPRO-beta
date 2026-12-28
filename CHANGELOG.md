# v0.66

- Preserve supported declared 3D vertical and SideVu positions, water level and associated provenance in projects.
- Apply dropout and Trace QC exclusion operations to trace ranges while preserving protected masks and neighbouring context.
- Reduce 3D detail overlay preparation time by vectorizing triangles fully inside the selected window.

# v0.65

- Retain detailed 3D curtain tiles while navigating and simplify the initial scene and status display.
- Add Copernicus terrain download options, water-mask exclusion, display styles and explicit approximate visual overlay.
- Save supported 3D scene settings and terrain resources with projects, with explicit warnings for unsupported scene elements.
- Add trace-range processing where supported and retain profile hover information while filter dialogs are open.

# v0.64

- Add actual vertical time-range cropping for seismic and radar profiles under Processing, with verified SEG-Y output and retained pickings.

# v0.63

- Add live drawn spectrum selection, bounded axes, zoom controls and PNG/XLSX export; fit wiggle amplitude to its window.

# v0.62

- Rename the visible seismic file type to Acoustic Seismics; internal identities are unchanged.

# v0.61

- Synchronize the wiggle cursor marker and offer full-trace or main-profile viewport range.

# v0.60.97

- Add File Info and interactive trace Wiggle; extend Frequency Spectrum with trace selection and logarithmic intensity.

# v0.60.96

- Add Make equidistant traces for seismic and radar, including gap preservation and derived SEG-Y export.

## 0.60.95

- Se agrega normalización de trazas por RMS en una ventana de tiempo configurable, con límite de ganancia.
- V.E usa una estimación de las separaciones GPS medidas cuando hay huecos y señala la aproximación.

## 0.60.94

- En Layers el candado desbloqueado usa el aspecto normal y el bloqueado se muestra en rojo.

## 0.60.93

- En Merge, un clic en la flecha azul o roja cambia la dirección del tramo.
- Cut y Merge consultan antes de reemplazar SEG-Y y publican los resultados con protección y recuperación de los archivos auxiliares.
- Al aceptar importar el resultado de Cut o Merge, se selecciona el perfil generado.
- El picking manual puede abarcar el perfil completo sin el límite anterior de trazas.
- El cursor de picking solo muestra la cruz sobre muestras válidas del perfil.

## 0.60.92

- Merge asigna el orden por selección y permite invertir intervalos sísmicos y de radar conservando su información por traza.
- Mute Above admite picking o tiempo fijo y transiciones directas, lineales, coseno o exponenciales; Top Mute deja de ofrecerse en el menú.
- El visor 3D abre con tracks y nombres de perfiles ocultos; se pueden mostrar desde la escena.

## 0.60.91

- Cut y Merge muestran el archivo y la traza bajo el cursor en el mapa.
- El mapa satelital recurre a teselas de menor resolución cuando Esri no tiene imágenes al nivel solicitado.

## 0.60.90

- Mute Below admite referencia exclusiva de picking o tiempo TWT fijo, con transición directa, lineal, coseno o exponencial.
- Picking: carpeta predeterminada junto al perfil, conserva borradores al cambiar color, interpolación conjunta ilustrada y doble clic equivalente a Enter; Add Horizon está en Picking Settings.
- Layers aprovecha su espacio y mantiene contraste comparable al editar capas existentes, recalculando la cadena completa.
- Merge ordenado admite perfiles de igual intervalo y origen con distinta longitud, preservando NoData en SEG-Y. La rueda desplaza la tabla y el diálogo dimensiona los nombres.

## 0.60.89

- Añade Remove Trace By — Waveform Similarity con selección visual de múltiples ejemplos, correlación sobre la capa visible y previsualización de coincidencias.
- Permite retirar trazas sísmicas por ID, cerrar huecos y deshacer/rehacer; conserva coordenadas, picking y procedencia y permite guardar/reabrir el proyecto.
- Cuando hay filtros visibles, su resultado queda incorporado en el perfil derivado; Undo restaura el estado y las capas anteriores.

## 0.60.88

- Conserva y presenta como NoData las trazas Bubbles TXT cuyo UTC retrocede; informa sus identificadores y no modifica las fuentes.
- Importación múltiple parcial para todos los formatos: se conservan los archivos válidos y se informan los fallidos.
- Inferno pasa a ser la paleta predeterminada para RSD; Thermal continúa disponible.

## 0.60.87

- Habilita la edición y el historial del picking automático largo de RSD con presupuesto de historial adaptativo.
- Mejora la carga y unión de perfiles extensos mediante almacenamiento temporal y admite SEG-Y Rev 2.1 para intervalos de muestreo fraccionarios compatibles.
- Amplía la capacidad del visor 3D para RSD extensos y añade textura de mayor fidelidad en el canal original activo de 16 bits.
- Verificación con datos reales Dickson y Pellaifa; consultar la auditoría para alcance y limitaciones.

## 0.60.86

- Improve automatic picking interaction, optional interpolation, filter progress and bounded import and merge workflows.
- Add 3D cursor-centered orbit, axis view controls, distinct Windows icon and a bounded navigation budget.
- Seismic SEG-Y Rev 2 and adaptive RSD curtain detail remain unvalidated and are not claimed as complete.

## 0.60.85

- Show project waypoints on small and large maps with active and secondary colors; export the last session waypoint, the current file or the project.

## 0.60.84

- Add session undo and redo for A–B measurements, erasure and endpoint movement; retain chronological history with brush strokes and waypoints.

## 0.60.83 — experimental 3D

- Request bounded, processed seismic detail for the visible 3D window as the camera zooms; retain missing-data masks and cancel stale requests.
- Restore SonarDZPRO-style pan, orbit and wheel zoom, add viewport navigation controls and use an oblique initial camera.
- Add a non-pickable relative zero grid where the active display frames permit it, and update the downward-wave main and 3D icons.

## 0.60.82 — experimental 3D

- Consolidate identical visible labels for modalities belonging to the same verified RSD recording; retain independently controlled aliases and visibility.

## 0.60.81 — experimental 3D

- Add independently controlled profile names and navigation tracks to 3D context menus, respecting incompatible vertical frames.
- Show the original source name separately from a scene-local alias in profile information.

## 0.60.80 — experimental 3D

- Identify Traditional and ClearVu by mode in the 3D layer tree.

## 0.60.79 — experimental 3D

- Retain both SideVu and recorded-bottom layers when a 3D scene contains both; keep incompatible relative frames isolated.
- Avoid declaring a seismic 3D snapshot stale solely because its active 2D profile changed.
- Prepare available RSD modes by recording, select the current mode or Traditional by default, and permit an explicitly approximate horizontal SideVu/sonar overlay.
- Add profile information, scene-local profile names and Fit Scene to the 3D layer context menu.
- Improve eligible textured seismic navigation conservatively, falling back when coverage or texture cannot be preserved.

## 0.60.78 — experimental 3D

- Restore a full curtain from the context menu of its picking-clipped view.
- Report trace intervals without a complete picking and check picking-to-curtain trace identity.

## 0.60.77 — experimental 3D

- Add a reversible 3D display cut below a selected per-file picking, available from curtain and category context menus when a compatible picking snapshot is available.
- Preserve unpicked intervals and disclose them; cut layers are snapshots and are invalidated when the 2D project changes.

## 0.60.76 — experimental 3D

- Fit the newly selected curtain when it replaces an incompatible vertical reference.
- Disclose that reduced curtain geometry approximates navigation.

## 0.60.75 — experimental 3D

- Enable the native maximize/restore control in live and saved-scene 3D windows.
- The intermittent native OpenGL failure in repeated complex test scenes remains under investigation.

## 0.60.74 — experimental 3D

- Scale the texture time-axis regularity tolerance to the actual interval and magnitude, including very small axes.
- Conservatively hide texture footprints that cross missing samples, invalid GPS or navigation-segment boundaries.

## 0.60.73 — experimental 3D

- Omit high-detail seismic texture when a two-velocity model or nonuniform time axis makes linear texture coordinates physically unreliable; retain the existing curtain and show the reason.

## 0.60.72 — experimental 3D

- Add bounded, display-only seismic textures independent of curtain mesh resolution; preserve textures in scene snapshots and clipped views.
- Refresh the original curtain's palette when filters are removed and synchronize seismic display changes on reopening.
- Require confirmation before exporting a textured curtain as VTP without its image texture.

## 0.60.71 — experimental 3D

- Add confirmed recorded-bottom lines to an existing 3D scene without replacing it.
- Start the 3D scene without a basemap and provide light/dark, clipboard and measurement tools beside the layer tree.
- Show the original file name once per curtain; inspect its processing stack or switch between original and processed data from the context menu.
- Apply each seismic file's saved palette and display settings, with independent source-based contrast, to its 3D curtain.
- Distinguish 3D viewer and saved-scene windows with an orange acoustic-wave icon.

## 0.60.70 — experimental 3D

- Add a face-on camera view for individual curtain layers in live and reopened 3D scenes.
- Refresh changed processing in the retained 3D scene when reopening, while keeping the rest of the session.
- Replace the top-level 3D menu with one viewer entry and arrange scene tools beside the layer tree.
- Limit interactive camera orbit, pan and zoom to the visible scene's display bounds.

## 0.60.69 — experimental 3D

- Preserve initial visibility of the active curtain in mixed-modality scenes.
- Frame the active profile initially when other visible acquisitions are much farther away.

## 0.60.68 — experimental 3D

- Defer viewport readback while background VTK scene work is active, and coordinate it with basemap actor creation.
- Avoid rendering layer changes before the 3D window is visible.

## 0.60.67 — experimental 3D

- Present VTK frames through a separate Qt viewport on Windows, addressing a black native viewport observed on a real Dickson project.
- Add a desktop-presentation check and coverage for interaction and retained-window reopening.

## 0.60.58 — experimental 3D

- Add stepwise orbit, pan and zoom camera controls to live and reopened 3D scenes.

## 0.60.57 — experimental 3D

- Avoid an unnecessary first viewport resize when changing visibility in a relative navigation scene.

## 0.60.56 — experimental 3D

- Keep the active-profile legend compact for large projects so it does not crowd out the 3D scene; all profiles remain in the layer tree.

## 0.60.55 — experimental 3D

- Add layer context actions to focus and toggle visibility; live curtains also offer clipping and layer export.
- Add a reproducible source-build render benchmark for an exported scene.

## 0.60.54 — experimental 3D

- Split consistent cross-profile surface intersections into shared display vertices; reject conflicting heights and overlapping segments with bounded work and cancellation.

## 0.60.53 — experimental 3D

- Give scene layer names more space and keep opacity controls compact in both live and reopened scenes.

## 0.60.52 — experimental 3D

- Add non-destructive curtain clipping in native vertical coordinates; retain source layers and gaps, and document interpolated display edges.
- Keep trace selection restricted to the source curtain when clipping makes trace provenance ambiguous.

## 0.60.51 — experimental 3D

- Add up to 20 named session-only camera viewpoints to live and reopened scenes. Restoring a viewpoint also restores vertical exaggeration and requires the same visible layers and vertical reference.
- Apply the same exaggeration and reference checks to the existing single camera viewpoint.

## 0.60.50 — experimental 3D

- Keep the satellite plane visible when disabling RSD overlay after switching to a compatible navigation layer; disclose the plane's −0.01 m visual offset in the confirmation.

## 0.60.49 — experimental 3D

- Add an explicitly confirmed RSD-bottom and satellite overlay on an arbitrary transducer-relative plane; it is not terrain, bathymetry, water level, or an absolute datum.
- Connect valid aligned four-tile DEM junctions conservatively, preserving NoData and documenting the visual interpolation.

## 0.60.48 — experimental 3D

- Join aligned, same-resolution Copernicus tile borders with display triangles only where all contributing elevations are valid; incompatible borders stay open with a warning.
- Verify a real RSD navigation track against synthetic georeferenced DEM and imagery without sending project coordinates online.

## 0.60.47 — experimental 3D

- Strengthen the synthetic 3D diagnostic to verify the terrain and orientation indicator independently in the framebuffer.

## 0.60.46 — experimental 3D

- Add a camera-following, optional X/Y/Z orientation indicator to live and reopened 3D scenes; its vertical axis does not imply a datum.
- Preserve the rejection of ambiguous trace selections when adjacent real GPS positions coincide.

## 0.60.45 — experimental 3D

- Avoid surface triangles that connect non-consecutive unshared points of the same curved profile; this is a conservative interpolation constraint, not geological validation.
- Verify the constrained geometry and its provenance after scene export and import.

## 0.60.44 — experimental 3D

- Place all 3D entry points in a dedicated menu next to Picking.
- Move the scene and terrain controls above the viewer, with scrollable rows and the layer tree on the left, inspired by SonarDZPRO.
- Add an integration check using a real RSD and explicitly synthetic terrain; this does not validate actual elevations or bathymetry.

## 0.60.43 — experimental 3D

- Recorded RSD bottom lines require an explicit depth-below-transducer interpretation; gaps remain gaps. Optional per-recording placement uses a documented constant transducer height and matching datum, retaining original relative lines.
- Placed lines can form an estimated surface, coexist with a documented water plane and terrain, and support measurements, sections and profile selection with trace validation.
- Scene and VTP exports document local XY offsets; scene archives and images retain visible terrain and imagery attribution. Source acquisitions remain unchanged.
- Experimental only: no per-ping transducer elevation or verified real bathymetric surface is inferred. See docs/scene3d_prototype.md and docs/auditoria_v0_60_43.md.

## 0.60.42

- Interpolate GPR horizons only when their time zero and relative-depth model are explicit; keep the resulting surface in the radar reference frame.

## 0.60.41

- Compare up to two compatible 3D surfaces along one section, keeping separate quality flags and recording unassigned local XY origins.

## 0.60.40

- Extract a 3D section from a selected terrain or interpolated surface, with gap-aware preview and reference-preserving CSV export.

## 0.60.39

- Retain up to 200 simultaneous 3D measurements, clear them together and include them in scene archives.

## 0.60.38

- Keep completed 3D measurements visible and metric when vertical exaggeration changes; cancel only unfinished endpoint selections.

## 0.60.37

- Include the completed 3D measurement as a read-only metric line and label in scene interchange exports.

## 0.60.36

- Require at least two profile horizons for surface interpolation; reject repeated profile identities and keep gap selection explicit.

## 0.60.35

- Preserve the 3D camera and vertical exaggeration on refresh when the local coordinate frame is unchanged. Other 3D-only work is not transferred.

## 0.60.34

- Refresh a connected 3D scene from 2D while keeping the previous viewer open until its replacement is ready.

## 0.60.33

- Warn when the connected 2D project differs from the 3D snapshot, including in exported PNG captions.

## 0.60.32

- Safely synchronize the active 2D profile only when the 3D controller supports it.

## 0.60.31

- Synchronize the active 2D profile indicator with the existing 3D snapshot without changing visibility or the camera.

## 0.60.30

- Bind mixed-project SideVu projections to their own source track for 3D profile selection and live 2D cursor visibility.

## 0.60.29

- Refresh vertical-reference notices after switching isolated layers, and include water-level captions only when visible in exported PNG images.

## 0.60.28

- Export the complete visible 3D viewport to a bounded, annotated PNG at up to twice the display resolution.

## 0.60.27

- Select and project a loaded SideVu recording in a mixed 3D project without switching the active profile.

## 0.60.26

- Preserve Traditional and ClearVu layers in mixed 3D projects with per-channel contrast and identity.
- Wait for queued worker completion before closing 3D graphics resources.

## 0.60.25

- Preserve source trace indices on 3D curtains and center the connected 2D profile when an unambiguous hit is validated.

## 0.60.24

- Validate scene interchange limits before committing an archive, preserving existing destinations on failure.

## 0.60.23

- Add an isolated synthetic Qt/VTK framebuffer diagnostic for Windows.
- Correct terrain imagery descriptions after changing layer visibility.

## 0.60.22

- Refine terrain display meshes for bounded imagery sampling; preserve original DEM and coverage gaps.
- Exclude unsupported single-line triangles from multi-line horizon surfaces.

## 0.60.21

- Add an explicitly documented water-level reference plane, isolated from incompatible vertical frames.

## 0.60.20

- Add explicitly confirmed, display-only alignment of surface-relative airborne radar to valid DEM faces.

## 0.60.19

- Show airborne radar in a surface-relative equivalent-distance frame when its explicit 2D surface reference is active, retaining gaps.

## 0.60.18

- Preserve usable terrain and Esri imagery when coverage is partial; show uncertain faces neutrally and record imagery provenance.

## 0.60.17

- Focus the 3D camera on selected visible layers or groups in live scenes and reopened snapshots.

## 0.60.16

- Show seismic curtains and horizons with the selected trace-local water and sediment velocity model, retaining gaps and provenance.

## 0.60.15

- Center the 2D view on an original trace selected on 3D navigation when the match is reliable.

## 0.60.14

- Add explicit selection of visible 3D profiles and confirmed navigation to 2D; reject stale project references.

## 0.60.13

- Link the active 2D profile cursor to the matching 3D navigation position using exact trace coordinates.
- Hide the cursor for missing GPS, incompatible references or changed source snapshots.

## 0.60.12

- Load Esri imagery asynchronously on an explicitly relative 3D display plane when a geographic CRS and the satellite basemap are enabled.
- Preserve terrain/reference separation and avoid inventing elevation; retain the offline viewer when imagery is unavailable.

## 0.60.11

- Display project waypoints and labels in the 3D navigation or SideVu plane, with explicit source and reference metadata.
- Preserve waypoint labels in exported scene snapshots and restore them in the archive viewer.

## 0.60.10

- Add 3D camera presets and a session-only viewpoint bookmark in live and archived scenes.
- Fix cumulative camera rotation on repeated reset; validate a real matching manual seismic picking.

## 0.60.9

- Select one explicit continuous segment per horizon for experimental surface interpolation.
- Retain matching line intersections and reject conflicting elevations; document selected sources.

## 0.60.8

- Reopen exported 3D scene snapshots as independent read-only views without requiring a 2D project.
- Validate archive integrity, provenance and bounded VTK geometry before opening; restore camera, visibility, colors and visual exaggeration.

## 0.60.7

- Add processed airborne radar curtains using the existing native-grid and segmented processing paths.
- Keep original and processed layers separate and preserve explicit, unverified delay interpretations.

## 0.60.6

- Allow SideVu 3D plan projection from recorded bottom or a compatible downward-channel horizon, including picking files.
- Preserve unique clock matching, missing pings and explicit picking provenance.

## 0.60.5

- Export experimental 3D snapshot interchange archives with native VTP layer parts, references, visual matrices and camera settings.
- Verify VTP data and archive hashes before atomic replacement.

## 0.60.4

- Show processed Traditional and ClearVu curtains using the native-ping 2D display processing path.
- Prevent simultaneous coincident original and processed curtains in isolated radar and sonar frames.

## 0.60.3

- Add experimental horizon surfaces, GPR and sonar horizons, processed GPR curtains and native VTP layer export.
- Preserve vertical reference separation, NoData and original acquisition data.

## 0.60.2

- Add display-only 3D processed seismic curtains, seismic horizons, GPR and airborne instrumental views, and recorded-bottom SideVu projections.
- Add isolated Traditional and ClearVu acoustic-range views and 3D vertical exaggeration.
- Synchronize runtime and package version metadata.

## 0.60.1

- Experimental 3D scene layers, seismic ORIGINAL curtains and explicit vertical placement.
- Local or Copernicus terrain and default Esri imagery, with bounded loading and explicit reference limitations.
- Terrain and relative profiles remain separate unless the user documents a shared vertical reference.

## 0.60.0

- Add an experimental, isolated VTK 3D navigation viewer with local metric coordinates, bounded geometry, explicit relative Z and preserved navigation gaps.

## 0.59.62

- Replace the picking eraser with a screen-sized circular brush. Resize it with + / - and erase the active horizon with an undoable click or drag.

## 0.59.61

- Move horizontal axis selection to Settings and verify exaggeration, picking, GPS gaps and measurements when switching between traces and distance.
- Remove the individual SideVu, paired overview and recorded-bottom display options from View.

## 0.59.60

- Make new horizon colors contrast with the active palette and display picking previews in the selected horizon color.
- Restore the selected history state with one click, including the visible picking.
- Save session-only checkpoints from History; restore them independently of normal history eviction and preserve a backup before restoration.
- Filter the recording selector by the active type and show newly imported recordings of a different type.

## 0.59.59

- Remove SideVu capture and enhancement, including its local and online AI components. The normal profile capture remains available.

## 0.59.58

- Clarify airborne gain timing; add airborne deconvolution and GPS-segmented 2D filters under validated header constraints.
- Export original or processed sonar PNG and SideVu plans with processing provenance.

## 0.59.57

- Allow additional screen-axis contraction after two presses at the full extent; display V. E.

## 0.59.56

- Add the exact Inferno LUT and persistent custom RGB palette import from JSON and CSV.

## 0.59.55

- Add radar interval export and compatible radar and RSD merge workflows.

## 0.59.54

- Export an RSD interval with all native channels and verify the resulting records.

## 0.59.53

- Smart Picking follows the selected processed layer for seismic peak modes and RSD.

## 0.59.52

- Validate uniform radar time grids and map sub-sample picks to the native axis.

## 0.59.51

- Wait for the current viewport before capturing, and protect the project during worker shutdown.

## 0.59.50

- Propagate viewport cancellation through spatial filters and migration.

## 0.59.49

- Render spatial-filter viewport updates in a cancellable background worker.

## 0.59.48

- Distinguish the active map track from lighter secondary tracks by acquisition type.

## 0.59.47

- Accelerate accurate spatial averaging with bounded blocks and cancellation checks.

## 0.59.46

- Improve spatial averaging numerical accuracy for extreme amplitudes; large windows can be slower.

## 0.59.45

- Add GPS-segmented trace differences for variable-delay SEG-Y, preserving missing support.

## 0.59.44

- Preserve geodesic vector behavior for single-pair coordinates without deprecated scalar coercion.

## 0.59.43

- Explain picking source mismatches without modifying the active catalog.

## 0.59.42

- Allow valid mixed-batch recordings to load when an RSD fails, with an explicit failure report.

## 0.59.41

- Correct provenance labels when exporting cuts with previously baked processing.

## 0.59.40

- Export variable-delay SEG-Y cuts with native trace timing, transactional readback and explicit provenance limitations.

## 0.59.39

- Thicker map tracks and an explicitly modeless, smaller auxiliary map window.

## 0.59.38

- Disclose coordinate-reference preservation limits for variable-delay SEG-Y exports.

# EchoDZPRO v0.59.37 RC38

- Energy decay y Gain function para SEG-Y con retardos variables usando el tiempo registrado; recorte y previsualización preservan geometría.

# EchoDZPRO v0.59.36 RC37

- Migración sísmica Kirchhoff y suma de difracción para SEG-Y con retardos variables y referencia temporal firmada.

# EchoDZPRO v0.59.35 RC36

- Ganancia sísmica por distancia: guarda la referencia de coordenadas de cada perfil y la reproduce al reabrir.

# EchoDZPRO v0.59.34 RC35

- Filtros Running mean X y Subtract running mean X con segmentación GPS y límite configurable por capa.

# EchoDZPRO v0.59.33 RC34

- SEG-Y con retardos variables: AGC, normalización por traza y ganancia por distancia cuando existe referencia métrica completa.

# EchoDZPRO v0.59.32 RC33

- SEG-Y con retardos por traza: exportación de capa procesada cuando sus ventanas originales están completas; ganancia y desplazamiento escalares.

# EchoDZPRO v0.59.31 RC32

- Lectura SEG-Y .seg con retardos por traza alineables, soporte de tiempos negativos y copia fiel del original; operaciones no validadas permanecen restringidas.

# EchoDZPRO v0.59.30 RC31

- SideVu en planta: seleccionar horizonte del proyecto o archivo .epick compatible. Smart Picking calcula tras Enter con dos anclas y muestra progreso cancelable.

# EchoDZPRO v0.59.29 RC30

- Mapa: tracks de RSD, sísmica, GPR y radar aéreo con colores y leyenda, vista conjunta y mapa grande no modal con cursor sincronizado.

# EchoDZPRO v0.59.28 RC29

- Importación múltiple RSD: se conservan los archivos válidos y se informan los errores por archivo; la cancelación sigue siendo atómica.

# EchoDZPRO v0.59.27 RC28

- KMZ de interpretación RSD: fondo y horizontes como líneas por tramos en lugar de un pin por traza; datos completos en CSV dentro del KMZ.

# EchoDZPRO v0.59.26 RC27

- Smart Picking RSD: usa fondo de sonda como guía cuando concuerda con las anclas; conserva huecos sin eco.
- Admite arrastrar archivos locales o un proyecto a la ventana principal.

# EchoDZPRO v0.59.25 RC26

- AI Online disponible dentro de Method.
- Cuenta y token cifrados para el usuario de Windows y esta versión.

# EchoDZPRO v0.59.24 RC25

- SideVu: opción experimental de ilustración IA en línea con cuota gratuita de Cloudflare, activada por el usuario.

# EchoDZPRO v0.59.23 RC24

- Captura SideVu: opciones de IA local Real-ESRGAN y Real-ESRNet, una o dos pasadas.
- Escala inicial RSD: aplica 2× cuando llega la calibración GPS.
- Etiqueta A–B con un decimal y unidad.
- Iconos de bloqueo, selección de intensidad y restablecimiento en Palette.
- Captura mejorada completa con el encuadre y dimensiones de la captura principal.

# EchoDZPRO v0.59.22 RC23

- Block Palette congela colores y niveles mientras se desplaza o cambia de perfil.

# EchoDZPRO v0.59.21 RC22

- SideVu: seleccionar una zona para ajustar los extremos de intensidad de la paleta.
- Exportar la captura mejorada con al menos el ancho de la vista principal.

# EchoDZPRO v0.59.20 RC21

- RSD: relación Y/X inicial de 2× cuando los datos permiten calcularla.

# EchoDZPRO v0.59.19 RC20

- SideVu: contraste automático relativo a la ventana visible, con umbral de sombras ajustable.
- Mejora de captura SideVu mediante reducción de ruido y contraste local acotado.

# EchoDZPRO v0.59.18 RC19

Add SideVu snapshot enhancement with local noise reduction and adjustable contrast.

# EchoDZPRO v0.59.17 RC18

Enable SideVu Y/X ratio, combined exports and named coordinate-system selection; improve A-B measurement interaction.

# EchoDZPRO v0.59.16 RC17

Use a gear icon for Picking Settings.

# EchoDZPRO v0.59.15 RC16

Load editable instrument-recorded RSD bottom into P1, preserving existing picks.

# EchoDZPRO v0.59.14 RC15

Add experimental two-medium airborne diffraction migration using frozen surface picking and confirmed flight height.

# EchoDZPRO v0.59.13 RC14

Explain GPR antenna separation and retained time origin with an interactive migration diagram.

# EchoDZPRO v0.59.12 RC13

Add constant-velocity Kirchhoff-type migration for ground radar.

# EchoDZPRO v0.59.11 RC12

Add RSD native-sample smoothing, a seismic and radar spectrum viewer, and improve migration across GPS gaps.

# EchoDZPRO v0.59.10 RC11

Confirm GPR acquisition settings, improve radar tracking and migration, synchronize filter naming and multi-file scope, and export layers including radar SEG-Y revision 2.1.

# EchoDZPRO v0.59.9 RC10

Confirm report-backed GPR settings, improve radar display and tracking, update waypoint exports and refine contextual picking controls.

# EchoDZPRO v0.59.8 RC9

Open the verified Cipreses A1 GPR acquisition without asking for its report-backed geometry; do not infer the interval from trace length for unverified files.

Allow entering a GPR sample interval in nanoseconds or sampling frequency in MHz, with reciprocal conversion.

# EchoDZPRO v0.59.7 RC8

Use temporary disk storage automatically for multiple recordings and project reopening. Check available disk space before RSD decoding.

Order RSD channels by modality, simplify the profile notice, place Picking last in the menu and allow setting the Y/X ratio from the indicator.

# EchoDZPRO v0.59.6 RC7

Add the selected application icon and launch the graphical application without a console. A separate CLI preserves diagnostics.

# EchoDZPRO v0.59.5 RC6

Improve Cut and Merge interval selection, map navigation, annotation tools and picking interactions. See docs/auditoria_v0_59.md.

# EchoDZPRO v0.59.4 RC5

Reorganize the workspace, add a physical distance view and revise Cut and Merge. See docs/auditoria_v0_59.md.

# EchoDZPRO v0.59.3 RC4

Improve picking workflow, filtered display contrast, map track tooltips, filter dialogs and viewport rendering. See docs/auditoria_v0_59.md for validation and limitations.

# EchoDZPRO v0.59.2 RC3

- Reject project destinations that resolve to a ReflexW companion header or share its file identity through a hard link.
- Revalidate ReflexW companion header SHA-256 hashes after all project profiles are decoded.
- Resolve the project destination directory before calculating relative recording paths and writing the project.

See docs/auditoria_v0_59.md.

# EchoDZPRO v0.59.1 RC2

Reject damaged Echo SEG-Y headers, support large valid extensions and revalidate source identity before project replacement. See docs/auditoria_v0_59.md.

# EchoDZPRO v0.59 RC1 2D audit candidate

Retain ReflexW trace headers and per-trace delays in NPZ; label unapplied delays in PNG and NPZ. See docs/auditoria_v0_59.md.

# EchoDZPRO v0.58 Airborne interpretation

Airborne native-time picking, reversible per-trace radar filters and native-grid exports. See docs/validacion_v0_58.md.

# EchoDZPRO v0.57.1 Surface-relative airborne view

Import explicit per-trace surface picks, preserve them in projects and switch between instrument and surface-relative displays. See docs/validacion_v0_57_1.md.

# EchoDZPRO v0.57 Airborne navigation and reference

Attach verified trace-matched airborne CSV navigation and retain explicit vertical reference parameters. The nadir calculator does not apply per-trace corrections to the image. See docs/validacion_v0_57.md.

# EchoDZPRO v0.56 ReflexW airborne radar

Open supported ReflexW radar pairs and compare missing UTM zones offline. Per-trace shifts remain unapplied and are indicated in the viewer. See docs/validacion_v0_56.md.

# EchoDZPRO v0.55 Airborne AD1 and AD2

Open airborne Float32 recordings with separate channel IDs, a native time axis in ns, inverted grayscale, integrity checks and project round trips. Keep external navigation detached.

# EchoDZPRO v0.54.1 Filter Info and coordinate settings

Add 63 interactive teaching examples with synthetic trace, section and spectrum comparisons. Default unassigned geographic coordinates to WGS 84 in the UI. Support local per-profile reference choices, compact raw sampling confirmation and optional manual CSV pairing. Enable saving GPR projects from File.

# EchoDZPRO v0.54 GPR exports

Export native radar sections as PNG or NPZ arrays. Export interpretation tables and georeferenced horizons with explicit instrument time in ns. Preserve gaps across missing radar records on exported GPS tracks.

# EchoDZPRO v0.53 GPR picking

Add manual and Smart Picking for GPR with an adjustable search radius in samples. Save horizons in instrument time (ns) in .echo and .epick. Keep GPR project loading from versions 0.50 through 0.52. Limit the GPR export menu to GPS products until radar interpretation exports are available.

# EchoDZPRO v0.52 GPR processing

Default to inverted grayscale with zero at mid-gray for GPR. Add 15 radar operations under Processing, GPR-specific bounds in ns and MHz, segmented NoData handling, cancellable layer evaluation, before/after comparison and project round trips. Keep original digital counts intact.

Keep the current profile overview during rapid zoom-out and overlapping map tiles during replacement. Use Esri by default for the active mapped track, including mixed TXT sessions.

# EchoDZPRO v0.51 GPR navigation and display

Separate instrument time, corrected TWT and optional depth in metres. Set time zero, velocity and antenna separation per GPR profile for the current session. Show embedded GPS distance or trace position. Keep native data, trace spacing and viewport unchanged.

# EchoDZPRO v0.50 ground radar preview

Open ground radar TXT profiles using explicit ns sampling and optional WGS 84 GPS. Preserve signed counts, partial records and acquisition identifiers. Save and reopen the original GPR profile. Choose GPS row direction independently of trace order when attaching LatLon coordinates to a seismic ReflexW profile.

# EchoDZPRO v0.49 RC1

Reorder recordings with undo and redo, save portable seismic filter presets, compare the last visible filter at matched display levels, inspect RSD channels by clock and range and project SideVu with a transducer-relative depth grid. See docs/auditoria_v0_49.md for limitations. Extend the offline Windows checks to cover presets, depth grids and the RSD comparison window.

# EchoDZPRO v0.48 beta

Use a dedicated Windows build environment. Include projection data, raster drivers, UI resources and dependency notices. Verify the packaged runtime with an isolated search path, a synthetic band-pass, a projection control, GeoTIFF readback and a Qt window cycle.

# EchoDZPRO v0.47

Add full Garmin index and amplitude comparisons, Dickson acquisition checks, ReflexW orientation diagnostics and independent velocity and filter checks. See docs/auditoria_v0_47.md for calibration limits.

# EchoDZPRO v0.46

Release the map provider menu, map credits and migration configuration dialog after use. Audit repeated window operations, picking cancellation, resizing and profile switching.

# EchoDZPRO v0.45

Add background recovery copies, File > Recover Project and a file picker for missing recordings. Verify replacements against saved hashes. Reject malformed profile records before loading sources.

# EchoDZPRO v0.44

Keep the session open during cancellation of background jobs. Show progress during project verification and save.

# EchoDZPRO v0.43.3

Ctrl+wheel zooms the screen horizontally and Shift+wheel vertically around the pointer. The seismic depth axis shows the active conversion velocities. The recording selector fits the active filename. The left toolbar groups display, measurement, marking and capture tools. In Layers, blue marks selection, green marks an unlocked layer and orange marks a hidden layer.

# EchoDZPRO v0.43.2

Use Picking > Add Horizon to add a horizon. The optional picking toolbar provides Manual Picking, Smart Picking and Picking Settings. Use Picking Settings to load, save or export the selected picking. XYZ text stores native horizontal coordinates with acoustic depth (m) or seismic TWT (ms). KMZ and Shapefile ZIP carry those values as attributes. Choose 0.1 to 100 percent of located picks in trace order.

# EchoDZPRO v0.43.1

Processing > 1D Filter > FFT Band-pass starts at 100 Hz, 700 Hz and 10% cosine transition when supported by the sampling rate. Apply updates the same layer until Close. Reopening from Processing creates a new layer. Double-click a layer to edit it.

Picking > Show/hide picking toolbar toggles the toolbar. In Seismics, choose Smart Picking and mark at least two traces. Enter previews the reflector with a +/-5 ms band. Orange indicates inference. Edit anchors to recompute, press Enter again to accept, or Esc to cancel. Reflector uses visible processing layers and keeps the interval between the first and last anchors.

# EchoDZPRO v0.43 - Rendimiento de navegacion sismica

Reutiliza trazas filtradas entre ventanas de la vista sismica con una cache acotada.

# EchoDZPRO v0.42 - Cache temporal y procesamiento por bloques

Cache SSD para RSD y sismica, con recortes y reapertura. El hito 0.41 de proyectos MATLAB se retiro del alcance.

# EchoDZPRO v0.40.1 - Processing

Use Processing beside Settings to add filters. Choose 1D Filter or 2D Filter on seismic profiles. Review all parameters together, then Apply or Cancel. Layers keeps the processing history and editing controls.

# EchoDZPRO v0.40 - Exportaciones SEG-Y y GIS

Exporta SEG-Y original o filtrado, PNG de la grilla nativa e interpretaciones CSV, MAT, SHP y KMZ. Ver limitaciones en docs/validacion_v0_40.md.

# EchoDZPRO v0.39 - Auditoria de interpretacion y filtros

Flujos de interpretacion sobre TXT y RSD, Top Mute por destino y deteccion de perdidas por RMS. Integra las paletas y el mapa de v0.37.1.

# EchoDZPRO v0.38 - Anotaciones y diagnostico de multiplos

Prediccion y candidatos de multiplos en TWT. Medidas verticales y AB. Borrado reversible por vista, persistencia de anotaciones en Merge y estimacion opcional de puntos de fondo SideVu.

# EchoDZPRO v0.37 - Migracion sismica y diagnosticos

Kirchhoff, suma de difracciones y variante experimental con parametros SI, capas reversibles y comparacion local de velocidades. Diagnosticos experimentales disponibles en Python. Geometria y velocidades requieren confirmacion.

# EchoDZPRO v0.36 - Deconvolucion sismica y navegacion en mapa

Filtros causales spiking y predictivo por traza con regularizacion explicita. Arrastre del rectangulo rojo integrado desde v0.29.5.

# EchoDZPRO v0.35 - Seismic trace QC and 2D processing

Use Trace QC to mask native records after reviewing the count. Dropout actions are limited to supported zero runs in ORIGINAL. Interpolation requires explicit selection and correlated neighbours. Local 2D filters work on full traces with adjacent native columns. Global background uses the full profile. The active profile must fit in memory.

# EchoDZPRO v0.33 - Frozen horizon filters and SideVu alignment

Use Layers > Add > Horizon filters with the selected picking. Mute Between retains the interval. Blank and crossing references leave traces unchanged. Flatten preview shows original samples below the selected horizon on a relative time axis. Original picking coordinates are unchanged. Includes the SideVu fix from v0.29.4.

# EchoDZPRO v0.32 - Manual and Smart Picking

Undo or redo draft anchors before committing with Enter. Esc discards the draft. Save Picking offers all horizons or one active horizon. Individual imports append a fresh interpretation and preserve existing horizons. A protected RSD bottom can only be restored into an empty unlocked P1. Full catalog files keep the existing schema.

# EchoDZPRO v0.29.3

Explicit per-source WGS 84 map display for unreferenced Bubbles TXT. Share the choice between overview and detail maps, retain native data and preserve tile colours. Retry failed visible tiles from the map toolbar.

# EchoDZPRO v0.29.2

Read headerless *_LatLon.csv with trace validation. Ask for DAT direction confirmation before linking these coordinates. Preserve original sample order. Extend real profile and Qt tests.

# EchoDZPRO v0.29.1

Projected BIN trace CSV with explicit horizontal CRS and validated one-based sequence. Avoid implicit scalar conversion for single-point map tracks. Add opt-in real project, picking and channel regression tests.

# EchoDZPRO v0.29 - Seismics and RSD audit candidate

Retain Qt menu actions for the lifetime of the window. Test channel restoration by entry ID, current Picking and Cut/Merge controls, UTF-8 credits and bounded trace sampling. See docs/validacion_v0_29.md for scope and open checks.

# EchoDZPRO v0.28 — Seismic gains

Layers > + > Gain: AGC-Gain, Energy decay (exponential), Gain function (power), Trace normalize and X-distance decay(db), matching the implemented SonarDZPRO catalog. Original scalar Gain/Offset remain available. Gain stages operate on calibrated seismic traces, with native distance or valid metric GPS distances required for horizontal gain. Full-profile reference distance is used in every viewport block; filtered Cut uses the parent distance before subsetting, while original-sample Cut retains the recipe and reanchors it to the cut profile. Parameters are remembered in the current session. Paste filters from appends portable recipes from another seismic profile, validating the destination before commit. Project persistence, layer visibility/lock/reorder and History remain unchanged. No additional dependencies or tools beyond the audited catalog. See `docs/validacion_v0_28.md`.

# EchoDZPRO v0.27 — Seismic 1D filters

Layers > + > 1D-Filter: Remove DC, Dewow, FFT Band-pass / Low-pass / High-pass, Butterworth Band-pass / Low-pass / High-pass, Notch, Mean Time and Median Time. The filter submenu is enabled for seismic profiles only. Parameters use Hz, ms, percent and integer order as in SonarDZPRO; the calibrated TWT axis determines the sample rate. Double-click a layer to edit; visibility, lock, reorder, undo/redo, History and project persistence use the existing layer system. ORIGINAL stays unchanged. The viewport evaluates complete native traces before subsampling; filtered Cut uses the same stack with bounded column slabs. Missing spans are filtered independently; too-short spans for the requested filter remain invalid. See docs/validacion_v0_27.md. No dependency changes or new tools beyond the original filter catalog.

# EchoDZPRO v0.26 — Merge Seismics

Cut & Merge > Merge seismic profiles. Select two or more compatible profiles in the table or on the map; preview the ordered chain, optionally select start/end traces on measured tracks, then Merge and Save. Default limits are 30 m, 30 s and 60 degrees, matching SonarDZPRO. If UTC is missing, require a unique directed spatial chain and confirmation. No Flip/reversal or synthetic gap traces. TXT-only sources can export Bubbles TXT (line endings normalized); all compatible sources can export SEG-Y rev1 IEEE Float32 if samples and time geometry are represented without loss. Original imported samples only; active filters are not baked, and baked Cut sources are rejected by the dialog. The `.merge.json` companion carries exact GPS metadata for SEG-Y, source trace record identifiers and remapped horizons; keep it with the output. Originals stay loaded; import the result optionally. Drawings/POI/waypoints and layer stacks are not transferred to the new merged profile. Qt acceptance and MATLAB sidecar interoperability remain pending. See docs/validacion_v0_26.md.

# EchoDZPRO v0.25 — Non-destructive seismic Cut

Cut & Merge > Cut seismic interval retains a contiguous 1-based range of the active seismic profile, defaulting to the visible traces. Select original samples (retain Layers) or bake visible pointwise Layers. Original file is never overwritten. Cut recipe is persisted in project schema 5; Undo/Redo uses bounded session history. Merge remains planned.

# EchoDZPRO v0.24 — Multi-profile location map\n\nKnown CRS tracks share Web Mercator even in Track only mode. Unknown CRS tracks remain separate. All button fits compatible profiles; map clicks use screen-space tolerance and preserve per-profile navigation.\n\n## 0.23 — Universal viewer
- Shared viewer: TWT and reference depth scale, configurable water/sediment velocities and optional interpreted bottom; local cursor depth.
- Seismic AB/depth measurement via existing sidebar; requires known local depth and cross-trace distance.
- Trace-number or cumulative-distance labels (trace-spaced, not resampled), symmetric percentile clipping, grayscale default, divergent palettes, polarity and visible auto contrast.
- Session-only per-source display settings. No dependency, project schema or source amplitude changes. Qt acceptance pending.

## 0.22 — Universal seismic import
- ReflexW DAT/PAR and numbered ??T/??R pairs, case-insensitive companion resolution, legacy 16-bit and modern 32-bit/double parameter layouts.
- SEG-Y fixed-length traces, rev 0/1, IBM float, IEEE float, signed 16/32-bit integer; big/little endian; scalar-aware trace coordinates.
- Headerless Bubbles BIN, explicit confirmed trace sample count and sample rate; little-endian IEEE Float32 trace-major layout.
- Automatic same-stem CSV, optional alternate CSV, explicit projected/geographic CRS; shared seismic viewer/picking and manifest metadata.
- No new dependencies. See docs/validacion_v0_22.md for scope and limitations.

## 0.21.2
- Unified picking GUI, session dispatch and unit conversion for calibrated vertical sonar and seismic profiles.
- Seismic sparse anchor-constrained Viterbi with polarity, contrast and bounded smoothing; unsupported gaps retained.
- Legacy single-horizon Bubbles MAT import/export with source filename/size, GPS and sampling checks.
- All native amplitudes remain immutable. No new readers or dependencies.

## v0.21.1 — RSD picking refinement

- Manual anchor preview and Enter/Esc, PCHIP with exact anchors and gaps.
- Smart multi-anchor local prominence and bounded median/quadratic smoothing.
- Retain prior picks on unsupported traces. No change to auto bottom detection.
- Regression tests and Windows Qt tests for segment commit/cancel.

# v0.21 (formerly planned v1.21)

- Bubbles DAT IEEE Float32 reader and trace-matched optional CSV metadata, explicit sampling rate, schema-4 persistence.
- Compact Cut & Merge menu; streamlined Picking, standalone .epick save/load.
- Brush, eraser, POI, waypoint (surface GPS KMZ), profile screenshot with flash, session history and persisted annotations.
- Previous numbering retained in roadmap and historical release notes.

## v1.20
- Production Bubbles TXT reader; exact signed word conversion, native GPS/UTC/Z and stable trace IDs.
- Mixed RSD/TXT import and project reopening; basic TWT preview.
- Cut/Merge moved to menu bar (disabled); icon-only Palette in left sidebar.
- Added independent real-data and synthetic regression cases.

# v1.19.10 — Recording workspace

- Append one or more RSD recordings atomically rather than replacing the project.
- Dynamic Open RSD / Add RSD action; filename selector with Add / Remove RSD files manager.
- Independent last active channel and viewport per recording; retain same-recording synchronized navigation.
- Preserve existing project identity, picking and processing histories, source CRS and native amplitudes.
- Reject duplicate recording paths/content and enforce remaining import memory budget.
- Explicit confirmation before removing recordings; no source deletion. File-management history boundaries are non-reversible.
- Existing project schema and startup dependencies unchanged.

# v1.19.9 — Map follow and compact workspace

- Full-height right panel, compact acoustic toolbar and left-aligned Picking.
- Default map auto-center and zoom, native trace hover cross, compact Esri credits, numeric map axes without titles.
- Home icon for Reset view; measurement commands only in the left toolbar.
- Preserve startup fixes and scientific amplitudes; new map model and Qt tests.

# v1.19.8 — Startup diagnostics

- Remove redundant grouped preflight import; launch the real GUI after package verification.
- Log command completion, elapsed time, application readiness and startup traceback dumps.
- Diagnose failed GUI startup with bounded, isolated runtime imports; retain PEP 440 verification and explicit repair.
- No changes to scientific processing or dependency versions.

# v1.19.7 — Startup hotfix

- Fix false certifi mismatch: compare installed and pinned versions using packaging.version.Version (PEP 440), including equivalent zero-padded calendar versions.
- Detect missing packaging at initial installation; verify library imports on every launch and distinguish version, compatibility and import failures.
- No dependency upgrades or RSD/UI changes.

# v1.19.6 — Maps, Layers & History

- Satellite (Esri World Imagery) default; right-click to switch to OpenStreetMap or track-only. Viewport tiles only; no persistent satellite cache. Attribution visible.
- Compact adjustable three-panel layout; bottom-aligned Layers, one control row, full-width along-track slider.
- Session History: last 20 actions; chronological undo/redo across picking, layer edits and RSD datum; import is a non-reversible baseline; opening a saved project resets history.
- Brush and waypoint actions remain unimplemented and must integrate with History when added. GUI and live tile validation pending.

# EchoDZPRO changelog

## v1.19.5 — Unified startup
- One Start BAT creates or validates the environment, installs pinned packages only when needed and launches the maximized application.
- Standard-library Tk splash precedes Qt installation; animated progress during pip, explicit stages otherwise. Qt handoff avoids duplicate splash. Startup log and bounded subprocess timeouts; optional repair.
- Removed separate Setup BAT. Test launcher remains independent. Windows visual integration pending.

## v1.19.4 — Workspace and location map
- Simplified File; multi-file selection retained in Open RSD. Removed top toolbar Undo/Redo/Export and Flip; functional picking eraser on left. View controls moved to bottom.
- Horizontal and vertical adjustable splitters; latest processing layer displayed first, with independent eye/lock controls. Processing history and evaluation order preserved.
- Optional viewport-only OpenStreetMap base map in small/large maps, explicit CRS transform to Web Mercator, adaptive zoom, bounded asynchronous downloads and cache. Off initially for privacy; native track fallback.

## v1.19.3 — RSD integer-memory hotfix
- Decode columns into contiguous working buffers, skip redundant whole-matrix finite masks for integer samples, retain immutable native data and padding mask.
- Replace uniform 16 bytes/cell import estimate with width-aware 8/12 bytes/cell; retain 1 GiB budget and atomic rejection. Estimates exclude existing sessions, GUI, index and general process overhead.
- Verified supplied two-frequency RSD (50/200 kHz): 43,286 pings, unchanged SHA-256, byte comparison of six native pings and bounded previews. No new GUI changes.

## v1.19.2 — Startup, palettes and acquisition-linked navigation
- Startup splash reuses the original SonarDZPRO vector sonar symbol rendered from sonarSplashCreate291.m; updated EchoDZPRO name, dynamic version and credits. Main window starts maximized (not exclusive fullscreen).
- Twelve display palettes with gradient previews and independent Inverse checkbox; reversal applies to PNG/KMZ visual products, not raw counts or numeric GeoTIFF.
- Removed duplicated toolbar Settings button; RSD datum remains in the Settings menu.
- Same-acquisition RSD viewport transfer uses monotonic native byte offsets across channels and combined SideVu rows; different sample counts are not equated. Retains compatible transverse limits and cached target transverse view on orientation changes. Normalized fallback for unavailable/nonmonotonic record axes. Boundary clipping may limit coverage.
- Core regression: 443 passed, 4 optional RSD checks skipped; 38 Qt tests and startup smoke pending on Windows.

## v1.19.1 — RSD usability and stability hotfix
- Combined SideVu in the main viewer for an unambiguous Port/Starboard pair of the same acquisition; all native pings retained, unique exact matches joined, other rows have NoData on the opposite side. View > Show individual SideVu channels remains available.
- Preserve relative longitudinal viewport when switching streams of the same acquisition and compatible transverse metric limits.
- Amber default, toolbar Palette menu, named horizontal CRS dropdown (advanced custom code optional), remove duplicate File button.
- Finite-only scatter markers, preserve horizon line gaps; release large map range signal on close.
- Native-side measurement and explicit side export in combined view. Cross-side measurements and joint plan export remain pending.
- Core 438 passed, 4 optional RSD tests skipped; Qt runtime not available in build environment.


## v1.19 — RSD datum settings (audit candidate)
- Project-level default horizontal CRS EPSG:4326, editable via Settings in the top toolbar; unknown allowed; no original coordinate or fingerprint changes.
- RSD schema 3 stores CRS and provenance; reads legacy schemas 1/2. Geographic exports use the project setting and record its origin; AB uses the selected ellipsoid.
- Core regression: 429 passed, 8 skipped; Qt not available. Full RSD audit, real complete-file validation and scientific SideVu interpretation remain open.

## v1.18 — RSD Export & SideVu Plan View
- Active-channel export with cancellable worker, PNG, GPS SHP ZIP/KMZ, SideVu plan PNG/GeoTIFF/KMZ.
- Flat-bottom projection with recorded depth or explicitly selected P1 exact clock matches; no invented CRS or interpolated holes.
- GeoTIFF float32 mean display counts with explicit mask; KMZ north-up reprojection; metadata and no-clobber atomic publication. DEM correction, combined swath, vertical-profile geographic products and Windows validation pending.

## v1.17 — RSD Multiple Picking
- Native manual points and explicit gaps, per-channel P1 and additional horizons; reversible atomic updates.
- Nonmodal two-anchor smart preview, bounded search, Enter/Escape; no extrapolation through absent echoes.
- Cancellable automatic bottom heuristic, preserving existing interpreted points.
- Visible horizon overlays; SideVu and unsupported axes disabled; no source modifications.
- Scientific MATLAB equivalence and GUI validation remain pending.

## v1.16 — Sonar measurement tools
- Native-sample AB, point depth and same-ping SideVu shadow height.
- Explicit metric axes and labelled local GPS approximation, flat-bottom ground geometry.
- Non-modal overlays, Escape cancellation and profile-change cleanup.
- Temporary measurements only; paired overview and scientific parity remain pending.

## v1.15 — RSD projects and offline maps
- Atomic multi-file import with cumulative memory estimate and content deduplication.
- Verified `.echo` save/reopen through worker dialogs; active profile, picks and processing retained.
- Small/large offline track maps, start/end markers, visible-ping bounding rectangle, click-to-select/center.
- Native coordinates, no inferred datum; direct rectangle dragging and custom markers deferred.
- New synthetic project and viewport regression; Qt/Windows pending.

## v1.14 — SideVu Viewer
- Independent Port/Starboard with per-ping slant range and ascending orientation.
- Raw 3-byte groups preserved, provisional MATLAB planAmp display, explicit cursor warning.
- Exact unique paired overview; no picking or synthetic combined source identity.
- Import order optimized under unchanged budget, selector order preserved.
- New regression tests and real prefix check; Qt/Windows and acoustic equivalence pending.

# v1.13 — ClearVu viewer (candidate)

- Common RSD import for native unsigned 16-bit Traditional and ClearVu channels; keep the Traditional-only API for compatibility.
- Per-channel original IDs, geometry, acquisition clock, native GPS, recorded bottom, layers and picking history remain independent. Unsupported SideVu and non-16-bit channels are reported, never substituted.
- Sequential allocation estimate includes current-channel working arrays and retained channels, with the existing 1 GiB budget; not a whole-process RAM bound.
- Compact channel selector with explicit duplicate disambiguation and detailed tooltips; concise profile notice, clearer axes and full-track navigation status. No automatic import-summary dialog; unavailable items accessible under View → Recording inspection.
- v1.12 Windows: 368 core and 27 Qt passed; 9 external-source/reference cases skipped; smoke passed. Manual Traditional import confirmed.
- v1.13: six new core cases passed, plus mixed-channel real-prefix check; Qt execution and MATLAB numerical/visual comparison pending. See docs/clearvu_v1_13.md.

# v1.12 — Traditional sonar viewer (candidate)

- Import single intact RSD through File, native unsigned 16-bit Traditional channels; dynamic identifiers and header frequency/band. Unsupported channels explicitly listed.
- Preserve native matrices, validity and per-ping start/end range, count, bottom and original byte offsets. Metric viewport nearest native samples; missing geometry blank; sample-index fallback if all ranges unknown.
- Display-only palettes, brightness/contrast, native cursor values and optional recorded bottom (not P1).
- Worker thread with cooperative cancellation; previous session remains on failed/cancelled read. Conservative estimated profile working arrays budget 1 GiB.
- Scientific and Windows/Qt acceptance remain open; test details in docs/traditional_v1_12.md.

# v1.11 — RSD multichannel decoder

- Added bounded lossless pulse access, header frequency bands and transducer port, native clock/range/depth/coordinate metadata and explicit time matching.
- Retained raw 3*N payloads with unresolved acoustic sample layout; MATLAB legacy 16-bit interpretation available for comparison only.
- Added CLI metadata summary and 11 decoder tests (including real-source test); 368 core tests passed, Qt modules skipped.
- Real complete-prefix comparison of 65,267 pulses; whole original and Windows validation pending.

# v1.10 — Garmin RSD structural index

- Strict, bounded index and CLI summary; unknown and empty records retained; dynamic grouping by channel/beam; stable original byte offsets and SHA-256.
- Synthetic and independent real-prefix validation; no amplitude decoding yet.
- User Windows v1.09 automatic gate passed, visual acceptance pending.

## v1.09 — Core stability audit (quality gate open)
- End-to-end synthetic disk fixture: preflight, cache, model, viewport, picks, processing, undo/redo, save/reopen and original bytes.
- Cancel project reads and writes cooperatively; preserve existing manifest on cancellation before atomic replacement.
- Do not recycle IDs from discarded redo branches within the current history; repair stale selection. Reject duplicate source streams at project creation.
- Correct embedded NUL path detection; normalize missing/unreadable cache entry errors.
- Avoid redundant float64 viewport conversion before processing; discard session and stop pending rendering when window closes.
- Separate validation stages with time limits, short tracebacks and smoke test. Full Qt/Windows quality gate remains open.

## v1.08 — Processing layer engine and georeferencing
- Immutable processing recipes (Gain, Offset), protected ORIGINAL, visibility, locks, order, independent bounded undo/redo.
- Viewport-only pointwise evaluation, fixed original contrast, preserved NoData.
- Project schema 2, read compatibility with schema 1.
- Native XY track and explicit pyproj WGS84 transformation API; no basemap or automatic CRS assignment.
- Qt integration candidate; no production readers or advanced filters.

## v1.07.2 — Compact sonar workspace

- Layout basado en sonarTopLayout264, pickingToolbarLayout398 y sideBarLayout384 de MATLAB.
- Selección dinámica superior, listas detalladas opcionales, iconos SVG propios, controles laterales y slider longitudinal.
- Panel de mapa sin datos ficticios, ORIGINAL protegido y controles futuros deshabilitados.
- IDs pytest cortos para fixtures binarios; corrección v1.07.1 conservada.
- Validación Qt y Windows pendiente.

# v1.07.1 — Windows compatibility candidate

- Separate path and descriptor metadata baselines in read-only file access.
- Add four regression cases for divergent metadata and actual source changes.
- Correct Qt test teardown order and add explicit cancel/discard test.
- Capture full test diagnostics to Validation_Log.txt.
- No interface redesign or scientific format decoder changes.
- Linux Python 3.13.5: 273 passed, 2 Qt modules skipped (19 Qt cases not executed).
- Windows retest required; complete original Windows tracebacks not available.

# Changelog

## v1.07 — 2D Viewer and Navigation (candidate)
- Added Qt-independent affine display geometry, bounded visible-window sampling, explicit index fallback and independent H/V zoom.
- Added PyQtGraph adapter with modality orientation, wheel/pan, arrows, per-channel viewport, fixed overview contrast and debounced rendering.
- No scientific resampling or modifications to source; irregular axes use explicit positional indices. Qt execution pending; production readers unchanged.

## v1.06 — Main Interface and Common Actions (candidate)
- Shared Qt shell with dynamic source-stream profiles, separate recording inspection, compact toolbar, Picking and protected ORIGINAL placeholder.
- Headless capability/controller with independent repeated modalities, optional verified frequency and SideVu side, no assumed channels; history-backed horizon metadata actions.
- Explicit synthetic demo; preview by indices only; no production import, project dialogs or graphical point editing. Qt tests authored, execution pending.

## v1.05 — Projects and Undo/Redo
- Added versioned JSON `.echo` manifest with original source hashes, explicit relocation, profile fingerprints and validated horizon restoration.
- Atomic same-directory publication; rejects overwriting sources, cleans staging files after handled failures.
- Added isolated bounded per-profile picking histories; failed/no-op commands preserve undo/redo, new edits discard redo.
- History is session-only; production loaders, autosave/recovery timer, keyboard bindings and Windows validation remain pending.

## v1.04 — Universal Multiple Picking
- Immutable source/channel-bound horizon catalog, stable P1–Pn, per-pick provenance and uncertainty, gaps, visibility and locking.
- Protected RSD bottom P1 with dedicated editing pathway; SideVu rejected in domain.
- Canonical TWT/depth units, valid-sample bounds, atomic batch edits and original-key projection after reorder.
- Optional real RSD preflight and TXT test-adapter regression; no real acquisition bundled. GUI and project persistence remain pending.

## v1.03 — Reader infrastructure and cache
- Added conservative format registry and headless batch preflight for Garmin RSD, Bubbles TXT/DAT and SEG-Y.
- Added read-only bounded binary I/O, scoped OS mmap, explicit flat NumPy array storage, cancellable hashing and progress.
- Added content-addressed atomic raw-source cache with quota, disk reserve, writer lock and failure cleanup.
- Preserved in-memory Profile model; real acquisition decoders and Qt acceptance remain pending.

## v1.02 — Scientific data model
- Added immutable numeric snapshots, explicit NoData masks, stable content/stream/record identities, semantic axes and native coordinates.
- Added selection/reorder identity validation and 56 core tests; updated parity C03.
- In-memory only; no readers or picking implementation yet. Qt acceptance remains pending.

## v1.01.1 — Python 3.13.5 migration
- Exact 64-bit runtime target; separate core and graphical dependencies.
- Added CI configuration for core, Qt and Windows package smoke tests; not run remotely.
- Qt acceptance remains pending.

## v1.01 — candidate, acceptance pending
- Added Qt environment probe with editable .ui, synthetic 2D image and input controls.
- Added provisional pinned dependencies, Windows venv/Designer/build scripts and accumulated tests.
- Inventory regression passed under Python 3.13.5 Linux; Python 3.12 and Qt installation blocked by environment; GUI and packaging not validated.

## v1.00 — functional inventory
- Audited MATLAB v3.122 source inventory and scope; 101 requirements, 948 modules, 31 processing dispatch types.
- No scientific readers, algorithms or GUI were migrated.
## 0.60.59 — experimental 3D

- Export interpolated surfaces as georeferenced GeoTIFF grids with pixel-centre sampling, quality flags and explicit vertical reference; vertical display exaggeration is removed.

## 0.60.60 — experimental 3D

- Add a separate packaged diagnostic for surface GeoTIFF export, reference, gaps and unexaggerated actor transforms.

## 0.60.61 — experimental 3D

- Add non-destructive layer-name search to the live and reopened 3D scene trees.

## 0.60.62

- Track long seismic intervals in bounded blocks joined at user-selected anchors; present Smart Picking errors visibly while preserving the draft.

## 0.60.63 — experimental 3D

- Open 3D scenes maximized and retain them on window close while the 2D project remains open.
- Move layer and category opacity controls to the context menu.
- Permit larger bounded processed seismic curtain snapshots and schedule a redraw after showing or restoring the 3D window.

## 0.60.64

- Distinguish the main modality selector with readable colours and simple modality icons.

## 0.60.65

- Show documented channel frequencies next to the recording name instead of in the file-type selector.

## 0.60.66

- Use a neutral modality selector, shorten channel labels, and remove the redundant combined SideVu suffix.

