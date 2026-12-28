# EchoDZPRO (beta)

**Desarrollado por Diego Zamorano y el Dr. Andrés Rivera, Universidad de Chile.**

EchoDZPRO es una aplicación para visualizar, procesar e interpretar perfiles geofísicos de sonar, sísmica acústica y radar. Permite trabajar con perfiles en 2D, aplicar filtros y ganancias, interpretar reflectores, consultar recorridos georreferenciados y explorar datos en un visor 3D experimental. El proyecto está en fase beta y sus resultados deben revisarse de acuerdo con las características de cada adquisición y las limitaciones documentadas.

**Developed by Diego Zamorano and Dr. Andrés Rivera, Universidad de Chile.**

EchoDZPRO is an application for viewing, processing and interpreting sonar, acoustic seismic and radar profiles. It supports 2D visualization, filters and gain, reflector interpretation, georeferenced tracks and an experimental 3D viewer. The project is in beta; results should be reviewed against the acquisition characteristics and documented limitations.

Current version: **0.66**. EchoDZPRO is a Windows application for visualizing and processing sonar, acoustic seismic and radar profiles. The 3D viewer is experimental; review the limitations and validation notes in [docs/auditoria_v0_66.md](docs/auditoria_v0_66.md).

En la distribución Windows, `Herramientas/Diagnose_3D.bat` ejecuta un diagnóstico sintético aislado del framebuffer 3D y guarda un informe temporal. La prueba no confirma la presentación en pantalla ni valida las interpretaciones científicas.

On Windows, open `EchoDZPRO_v0.66.exe` for the graphical application without a console. `EchoDZPRO-CLI.exe` is included in the internal folder for diagnostic commands.

The 2D application remains a candidate pending full user acceptance. This release
adds an experimental, separate-process 3D viewer with navigation, profile curtains,
terrain and interpreted surfaces subject to documented scientific limitations. See docs/scene3d_prototype.md
and docs/auditoria_v0_59.md. ReflexW exports retain trace header and delay provenance.

RC3 rejects project destinations that point to ReflexW companion headers, including symbolic and hard links. Reopening verifies the companion header hashes after decoding all profiles. Saving through a linked directory writes source paths relative to the resolved directory.

In v0.58, airborne radar supports manual and Smart Picking in instrument time, per-trace filters, and native-grid PNG/NPZ exports. Spatial filters, deconvolution and correction of individual ReflexW delays remain pending. See docs/validacion_v0_58.md for implementation and validation limits.

For a surface-relative airborne view, choose View > Load airborne surface CSV. This is a separate CSV from navigation: it requires the `trace,surface_ns` header and supplies instrument-time surface picks per trace. The view uses nearest-sample display and does not apply ReflexW delays. See docs/validacion_v0_57_1.md.

For airborne navigation, choose View > Attach airborne navigation CSV or attach it during Advanced import. This CSV supplies Easting, Northing, elevation and one-based trace number; verify row-to-trace correspondence and CRS/elevation reference yourself. The airborne reference calculator uses explicitly supplied values and does not change the image. See docs/validacion_v0_57.md.

ReflexW airborne radar pairs open with their embedded navigation. When the UTM zone is unknown, compare 18S and 19S on an offline map. Per-trace shifts are retained and are not applied to the displayed time axis. See docs/validacion_v0_56.md.

As of v0.55, File > Open File accepted .ad1.bin and .ad2.bin airborne radar channels. The documented San Quintín flight pattern uses 8192 Float32 little-endian samples at 2.5 ns; confirm geometry for other flights. Settings > Advanced import allows overrides. Processing and picking were still pending in v0.55 and were added later, in v0.58. See docs/validacion_v0_55.md for the historical scope and docs/validacion_v0_58.md for the later implementation.

Processing > Filter Info opens an interactive library. Info inside a parameter form starts a separate teaching example. Changes in the example never apply to the profile.

Geographic coordinates without a datum default to WGS 84. Use Settings > Profile coordinate reference to select another CRS, UTM zone and hemisphere or unassigned XY. These preferences are local to the current computer. Settings > Advanced import enables manual pairing. See docs/validacion_v0_54_1.md.

Ground radar preview. Open a GPR TXT with File > Open File. Confirm the number of samples and sample interval in ns. Select the Cipreses preset only for matching acquisition settings. Embedded GPS is used without joining an external CSV. Use View > GPR display settings to configure time zero, velocity and antenna separation for this session. Open Processing on a GPR profile for radar-specific processing in ns and MHz. See docs/validacion_v0_52.md for filter limits.

GPR horizons use instrument time in ns. Use two or more Smart Picking anchors and Enter to preview, then Enter to accept or Esc to cancel. The default half-width is eight samples. See docs/validacion_v0_53.md.

Use File > Export on a GPR recording for the full native PNG, scientific NPZ arrays, GPS or interpretation products. Use Picking > Settings > Export Picking for a selected horizon. Vertical pick values are instrument time in ns. See docs/validacion_v0_54.md.

For the Windows candidate, extract the entire ZIP and double-click EchoDZPRO_v0.66.exe. Keep the _internal folder beside it. The application does not require a recording to start.

To rebuild from source, use Build_Windows.bat with Python 3.13.5 x64. The default build environment is .build-env. Set ECHO_BUILD_ENV to use a separate dedicated environment.

See docs/auditoria_v0_47.md for scientific checks and limits, and docs/validacion_v0_46.md for the Windows interface audit.

Use File > Recover Project... to browse recovery copies by modification date. Every three minutes, a visible session with unsaved changes and project saving enabled can write a separate .echo copy in local application data. A modal dialog or a running recovery job postpones the copy until the next interval. Keep the original recordings. If a recording moved, locate it when prompted. EchoDZPRO checks its SHA-256 before loading. Use Save Project after recovery to choose a permanent destination.

Closing the main window during a background job requests cancellation. The project stays open so you can review the result and close again. Save progress reports profile verification and writing.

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

# EchoDZPRO v0.29.3 - TXT location map

For a Bubbles TXT known to use WGS 84 latitude and longitude, click **Use WGS 84 map** below the track. The selection applies only to this file's maps on this computer. Click WGS 84 again to clear it. Right-click the map to choose satellite imagery, street map or track only. Online maps send visible tile indices to the provider. Retry map appears when downloads fail.

## v0.29.2 - Bubbles geographic CSV

Attach a headerless *_LatLon.csv in latitude, longitude, elevation (m), trace (1...N) order. For DAT, verify trace direction before attaching GPS. Reversed exports require a separately verified coordinate table in DAT order. See docs/validacion_v0_29_2.md.

## v0.29.1 - Windows seismic audit

For a headerless Float32 little-endian BIN, confirm the sampling rate and samples per trace. Attach a CSV with named geographic columns or select the projected format by entering a known metric CRS. Projected CSV rows must be Easting, Northing, elevation in metres, trace number (1 through N), without a header. No vertical datum is inferred. Save the project to retain imported coordinates.

See docs/validacion_v0_29_1.md for the acceptance record.

## v0.28 — Seismic gains

Layers > + > Gain: AGC-Gain, Energy decay (exponential), Gain function (power), Trace normalize and X-distance decay(db), matching the implemented SonarDZPRO catalog. Original scalar Gain/Offset remain available. Gain stages operate on calibrated seismic traces, with native distance or valid metric GPS distances required for horizontal gain. Full-profile reference distance is used in every viewport block; filtered Cut uses the parent distance before subsetting, while original-sample Cut retains the recipe and reanchors it to the cut profile. Parameters are remembered in the current session. Paste filters from appends portable recipes from another seismic profile, validating the destination before commit. Project persistence, layer visibility/lock/reorder and History remain unchanged. No additional dependencies or tools beyond the audited catalog. See `docs/validacion_v0_28.md`.

# EchoDZPRO v0.27 — Seismic 1D filters

Layers > + > 1D-Filter: Remove DC, Dewow, FFT Band-pass / Low-pass / High-pass, Butterworth Band-pass / Low-pass / High-pass, Notch, Mean Time and Median Time. The filter submenu is enabled for seismic profiles only. Parameters use Hz, ms, percent and integer order as in SonarDZPRO; the calibrated TWT axis determines the sample rate. Double-click a layer to edit; visibility, lock, reorder, undo/redo, History and project persistence use the existing layer system. ORIGINAL stays unchanged. The viewport evaluates complete native traces before subsampling; filtered Cut uses the same stack with bounded column slabs. Missing spans are filtered independently; too-short spans for the requested filter remain invalid. See docs/validacion_v0_27.md. No dependency changes or new tools beyond the original filter catalog.

# EchoDZPRO v0.26 — Merge Seismics

Cut & Merge > Merge seismic profiles. Select two or more compatible profiles in the table or on the map; preview the ordered chain, optionally select start/end traces on measured tracks, then Merge and Save. Default limits are 30 m, 30 s and 60 degrees, matching SonarDZPRO. If UTC is missing, require a unique directed spatial chain and confirmation. No Flip/reversal or synthetic gap traces. TXT-only sources can export Bubbles TXT (line endings normalized); all compatible sources can export SEG-Y rev1 IEEE Float32 if samples and time geometry are represented without loss. Original imported samples only; active filters are not baked, and baked Cut sources are rejected by the dialog. The `.merge.json` companion carries exact GPS metadata for SEG-Y, source trace record identifiers and remapped horizons; keep it with the output. Originals stay loaded; import the result optionally. Drawings/POI/waypoints and layer stacks are not transferred to the new merged profile. Qt acceptance and MATLAB sidecar interoperability remain pending. See docs/validacion_v0_26.md.

# EchoDZPRO v0.25 — Non-destructive seismic Cut

Cut & Merge > Cut seismic interval retains a contiguous 1-based range of the active seismic profile, defaulting to the visible traces. Select original samples (retain Layers) or bake visible pointwise Layers. Original file is never overwritten. Cut recipe is persisted in project schema 5; Undo/Redo uses bounded session history. Merge remains planned.

# EchoDZPRO v0.24 — Multi-profile location map\n\nKnown CRS tracks share Web Mercator even in Track only mode. Unknown CRS tracks remain separate. All button fits compatible profiles; map clicks use screen-space tolerance and preserve per-profile navigation.\n\n# EchoDZPRO v0.23 — Universal viewer calibration

The same ProfilePlot is used for sonar and all seismic formats. View > Seismic display settings selects a constant or two-layer velocity model, reference horizon, clipping percentile, symmetric amplitude levels, polarity and trace-spaced distance labels. The right depth axis references the middle visible trace; cursor and measurements use local picks. No depth-domain resampling or change to native TWT, samples or interpretations. Missing bottom picks are not extrapolated. AB and Point Depth use the same sidebar tools. View > Auto contrast uses a bounded sample of the visible interval. Per-channel visual settings are retained during the session only. See `docs/validacion_v0_23.md`.

# v0.22 — Additional seismic formats
Open File / Add Files now accepts ReflexW DAT/PAR and numbered T/R pairs, SEG-Y, and headerless Bubbles BIN. The latter requires confirmed samples per trace and sampling rate. Same-stem GPS CSV is found automatically; without a matching CSV, the UI offers manual selection and a known CRS for native coordinates. All use the existing seismic profile and .epick interpretation system. See `docs/validacion_v0_22.md`.

# EchoDZPRO v0.21.2 — Unified Picking

Traditional, ClearVu and Bubbles TXT/DAT now share the same manual and Smart Picking UI: anchors, preview, Enter commit, Esc cancel. RSD stores metres; seismic stores TWT milliseconds. SideVu remains excluded. Save/Load `.epick` preserves all horizons of the active stream; `.echo` preserves the full project. Legacy seismic `.mat` interchange is limited to a single horizon on a complete sequential Bubbles recording with matching metadata. See `docs/picking_unified_v0_21_2.md`.

# EchoDZPRO v0.21.1 — RSD picking refinement

Manual Picking: select anchors, Enter to commit one smooth segment, Esc to cancel. Smart Picking supports multiple anchors, contrast-based peak tracking and bounded smoothing. Settings include smart contrast and smoothing window. See `docs/picking_smooth_v0_21_1.md`.

# EchoDZPRO v0.21 — Bubbles DAT and annotation tools

Starting with this release, public numbering is 0.xx (roadmap 1.21 → 0.21). Start with `Start_EchoDZPRO.bat`. File > Open File / Add Files supports RSD, Bubbles TXT and Bubbles DAT. DAT asks for sample rate and optional trace-matched CSV. Picking is compact, Cut & Merge is a single menu, and the left sidebar includes brush (right-click color), eraser, POI, surface GPS waypoint KMZ, and screenshot. Project schema 4 saves DAT metadata and annotations, while reading old schemas. See `docs/lector_bubbles_dat_v0_21.md` for details and limitations.

## Historical v1.20 notes — Bubbles TXT seismic reader

Start_EchoDZPRO.bat remains the single entry point (Python 3.13.5 x64).
File > Open File / Add Files accepts one or more Garmin RSD and Bubbles TXT recordings. Existing recordings, interpretations, layers and viewport state are preserved when adding; mixed projects can be saved/reopened. Seismic TXT has a basic native TWT preview; full seismic-specific viewer and picking/export workflows are later roadmap milestones. Cut and Merge are reserved disabled actions in the menu bar until v1.25/v1.26. Palette is an icon-only left sidebar button with 12 gradient previews and Inverse.

Bubbles TXT uses the signed left-aligned 16/24-bit word convention of the MATLAB reference, not IEEE float bit reinterpretation. Amplitudes are exactly represented in Float32 16-bit-equivalent counts. UTC fixes remain unchanged in the reader's header index; the profile uses relative seconds with midnight rollover and repeated times retained. No interpolation of positions, no inferred seismic CRS or vertical datum. Optional Z is retained in meters per the reference convention. Records with irregular lengths are explicitly reported and excluded only if a dominant complete length covers >=90% of records; source IDs remain original 1-based trace ordinals. Invalid syntax and unsupported retained words fail the import. Two bounded passes compare hashes and file stat signatures. The shared memory budget remains 1 GiB estimated, not total process RSS.

CLI: `python EchoDZPRO.py --decode-txt path/to/recording.txt`.

# EchoDZPRO v1.19.10 — Recording workspace

File > Open RSD becomes Add RSD once recordings are loaded. Both dialogs accept multiple files. The filename selector above the acoustic plot lists loaded acquisitions and offers Add / Remove RSD files. The modality selector lists channels of the selected recording. Switching recordings restores the last selected channel and its previous zoom/pan in this session; switching modalities of the same recording continues to synchronize the acquisition interval. Adding recordings preserves current edits, CRS, histories and views. Remove selected recordings from the session only, after confirmation. Opening a saved project replaces the session and starts fresh navigation history. Save Project stores all loaded recordings and their interpretations and processing, as before; viewport state is session-only.

The estimated 1 GiB import budget is shared with retained recording arrays, not a guarantee of total RAM use. If a batch does not fit, is duplicate, damaged or cancelled, nothing is appended. Add/remove are non-reversible journal boundaries to avoid retaining large recordings for undo. Removing a recording keeps prior history labels but drops older global undo callbacks. Original acquisitions are never deleted.

# EchoDZPRO v1.19.9 — Map follow and compact workspace

Location Map starts in auto-center/zoom mode. The target button toggles following; the red rectangle tracks the visible acquisition interval, including both SideVu channels. The cyan cross marks the actual cursor trace GPS when available. Right-click to choose provider or show map credits. Esri full attribution is accessible via the compact Esri credits button; OSM retains its visible attribution. Map tick labels remain, with CRS and units in the tooltip. Picking sits beside Palette; the full-height right column begins immediately below the menu. Reset View uses a home icon, and measurement tools are on the left only.

# EchoDZPRO v1.19.8 — Startup diagnostics

Start_EchoDZPRO.bat checks the installed pins and pip compatibility, then launches the actual Qt application directly. The redundant grouped import probe is removed. On a failed GUI launch, isolated runtime-library probes identify the first failing or timing-out module; Startup_Log.txt includes command exit codes, elapsed times, and startup traceback dumps. No automatic reinstall after GUI failure. The corrected Bootstrap_EchoDZPRO.py can replace the v1.19.7 launcher in place.

# EchoDZPRO v1.19.7 — Startup hotfix

Double-click `Start_EchoDZPRO.bat`. The startup window appears before Qt is installed, creates the local environment if necessary, checks dependency pins using PEP 440 version equivalence and installs only when required. The maximized Qt main window takes over once ready. The first setup needs Python 3.13.5 x64 with Tcl/Tk and normally internet access. Later launches can run offline with the same valid environment. Every launch verifies library imports. If updating v1.19.6 in place, the corrected Bootstrap_EchoDZPRO.py can be used without reinstalling the existing .venv. Diagnostics are appended to `Startup_Log.txt`. Optional explicit repair: `Start_EchoDZPRO.bat --repair` from CMD. `Run_Tests.bat` remains optional and separate.

## v1.19.4 — Workspace and location map

File contains Open RSD (one or more files), Load Project, Save Project and Export. Edit retains Ctrl+Z/Ctrl+Shift+Z for horizon history. View controls are below the profile, the picking eraser is on the left, and the right pane has two draggable splitters. Processing layers are displayed latest-first, ORIGINAL last; computation still runs in the original order. Enable Online base map (OSM) in Location Map to fetch only visible tiles at adaptive resolution. This sends the visible geographic area to OpenStreetMap; no acoustic data is sent. It is off initially and track navigation remains available offline. See docs/workspace_v1_19_4.md.

The RSD importer uses width-aware memory accounting and contiguous per-ping working buffers. The 1 GiB estimated array budget remains in force; it is not a total process RAM cap. Large imports may still need out-of-core storage in later versions. See docs/validacion_v1_19_3.md for the previous memory hotfix.

At startup a splash displays the original sonar symbol, EchoDZPRO version and developer credits. The main window opens maximized. Use the Palette toolbar button (or View > Palette) to choose among twelve palettes, with gradient previews and an independent Inverse checkbox. Settings is available exclusively in the top menu. When switching RSD channels of the same acquisition, the longitudinal view is transferred via original byte record offsets (not equal trace indices); SideVu uses the vertical acquisition axis. Missing coverage is clipped, and unsupported mappings fall back to proportional navigation. Existing native data and project format are unchanged.

## v1.19.1 — RSD usability hotfix
Use File > Open RSD. SideVu Port + Starboard appears as a single selector item when a unique compatible pair exists. Both sides retain original data; unmatched or ambiguous pings remain as separate rows with NoData on the opposite side. View > Show individual SideVu channels allows separate review and processing. The combined axis is acquisition row order, not distance or verified time synchronization. Export explicitly selects a native side. Measurements work within one side; cross-side AB is not implemented. Amber is the initial palette; change it using the Palette toolbar button. Settings offers named CRS choices with WGS84 as default, plus advanced custom geographic EPSG. Zoom follows normalized along-track position for the same acquisition; this is not exact GPS alignment.

Run Start_EchoDZPRO.bat and optionally Run_Tests.bat. See docs/validacion_v1_19_1.md for scope and limitations.


Python 3.13.5 x64 · PySide6 · Qt Designer · PyQtGraph. Migración modular de SonarDZPRO MATLAB v3.122, limitada a RSD (Traditional, ClearVu, SideVu) y Seismics. No incluye radar ni visualizador 3D.

**Estado:** las tres modalidades RSD se pueden importar en proyectos multiarchivo; SideVu conserva la interpretación provisional de 3*N bytes. v1.12 validada en Windows; las nuevas interfaces requieren regresión Qt.

## v1.18 — RSD Export & SideVu Plan View
File → Export RSD: active-channel display PNG, GPS Shapefile ZIP/KMZ, and SideVu flat-bottom plan PNG/GeoTIFF/KMZ. Explicit CRS required for georeferenced outputs. See `docs/export_rsd_v1_18.md` for assumptions, budgets and limitations.

## v1.17 — RSD Multiple Picking
See `docs/picking_rsd_v1_17.md`. Manual picks, gap erasure, Smart Picking (two anchors, Enter to accept, Esc to cancel), and cancellable automatic bottom detection are available for Traditional/ClearVu. P1 is protected; P2–Pn independent. Review the heuristic detections; original amplitudes and recorded bottom are unchanged. Qt validation pending.

## v1.16 — Sonar measurement tools

Use Measure or the left toolbar: AB distance, Point depth, Shadow height.
Click valid native samples; Escape cancels or clears the temporary overlay.
SideVu height locks the second click to the first ping; recorded depth and flat bottom are required.
AB uses native metric coordinates or a labelled local spherical GPS approximation,
not an assigned CRS. SideVu ground distance uses local course-derived heading.
Measurements are temporary, not project picks. Paired overview is display-only.

## v1.15 — RSD projects and offline maps
- File → Create RSD project (multiple files)... selects independent recordings in one atomic transaction. Existing session survives failure/cancellation. Duplicate content rejected.
- File → Save RSD project... / Open RSD project... persists the active profile, interpretations and layers in a verified `.echo` manifest. Original recordings remain separate and required. Undo history is not serialized.
- Select an active profile in the channel selector or by clicking the closest compatible track in the map. View → Large offline map... uses the same tracks and viewport annotation. Start/end markers are green/red; red rectangle is a padded native-coordinate bounding box of visible pings. Click to recenter; direct rectangle dragging and user-defined waypoints are deferred.
- RSD angular coordinates are displayed in their native encoding, with unknown CRS. No geodetic distance or geographic basemap is inferred. Unknown non-RSD CRSs from different sources are not overlaid.
- The 1 GiB estimate is cumulative across selected files for retained and transient matrices/metadata; excludes existing session, Qt and other overhead. Out-of-core loading, source relocation UI, satellite basemap and absolute datum validation remain pending.


## v1.14 — SideVu Viewer
- File → Open RSD... imports all supported channels, including independent Port and Starboard. Mixed 2/3-byte widths within one stream are not supported.
- Signed slant range: port negative, starboard positive, ping order ascends. Water-column echoes remain present; recorded bottom is an optional guide, not P1.
- Three-byte payload groups are retained losslessly as uint32 codes. Display uses the first 2*N bytes as little-endian words per MATLAB planAmp, explicitly provisional. No claim of calibrated 24-bit amplitude or sample layout.
- View → SideVu paired overview... selects a pair from the same acquisition, using unique exact timestamps only. This bounded overview omits ambiguous/unmatched pings (available in individual channels); its y axis is pair order, not time or distance. Not a scientific product.
- Import ordering minimizes estimated working memory, restores source selector order. Existing 1 GiB matrix/metadata estimate is unchanged; not a total process RAM guarantee.
- Ground projection, measurement tools, broader time matching, direct MATLAB comparison and Windows GUI validation remain pending.

## v1.13 — ClearVu Viewer
- File → Open RSD... imports all supported Traditional/ClearVu channels of a single intact file. Select channels independently in the upper combo box.
- Each channel keeps native amplitudes, its own metric geometry, original ping IDs, GPS coordinates and relative clock. No resampling between channels. Unsupported channels can be inspected from View; no blocking summary dialog.
- Compact labels, clearer axes and full-track indicator. Detailed information remains available through tooltips and the Profiles/Recording inspection panels.
- Conservative peak working-array estimate: 16 bytes/current cell, 3 bytes/retained cell, 512 bytes/ping. Budget 1 GiB; not total memory usage; old session, index and GUI overhead excluded.
- Python: `from echodzpro.readers.traditional import import_rsd`; the legacy `import_traditional` remains Traditional-only.
- SideVu, distance/time axis choices for irregular pings, map basemaps, exact scientific comparison with MATLAB and GUI acceptance remain pending.

## v1.12 — Traditional Sonar Viewer
- File → Open RSD (Traditional)...; choose one intact RSD. Cancel or failure preserves the previous session. Unsupported channels are listed.
- Native unsigned 16-bit matrix, per-ping acoustic range and separately recorded bottom. Unknown ranges blank on metric view; if all unknown, explicit sample-index view.
- View → Palette, Brightness / contrast, Show recorded bottom (not P1). Cursor reports raw native sample and recorded bottom. Zoom and navigation remain available.
- Working-array estimate capped at 1 GiB, not a total RAM guarantee; larger imports rejected rather than silently decimated. Out-of-core import pending.
- No scientific datum inferred. Project menu, other modalities, manual picking on image and Qt acceptance remain pending.

## v1.11 — Garmin RSD multichannel decoder (historical)
- Windows CMD: `.venv\\Scripts\\python.exe EchoDZPRO.py --decode-rsd "C:\\Data\\Recording.RSD"`; JSON metadata summary, strict whole-file validation. No full matrix allocation. No GUI integration yet.
- Python: `from echodzpro.readers import RSDRecording, match_times`; `r = RSDRecording(path)`; `r.channels`; `r.transducer(channel)`; `r.iter_channel(channel, beam, start=0, stop=10)`.
- Each pulse carries file offset, original channel/beam, sample count, time in milliseconds, reported depth and range endpoints in meters, native angular coordinates (datum not confirmed), raw payload and immutable code array. `ranges_m()` returns a linearly spaced axis only for valid endpoints; this follows the MATLAB raster convention, not a new calibration.
- For 2*N bytes, unsigned little-endian 16-bit counts follow MATLAB planAmp. For 3*N bytes, contiguous groups are retained losslessly as unsigned integers and **not accepted as calibrated acoustic amplitudes**; `legacy_16bit_counts()` exposes the first 2*N bytes interpreted like MATLAB for comparison. SideVu sample layout acceptance remains open.
- Header frequencies in Hz and port ID are metadata, not guessed transducer model. Garmin epoch convention follows MATLAB; timezone and datum not asserted. Missing fields remain None. Negative decoded depths are missing. Unknown records remain indexed but not interpreted.
- Explicit nearest time matching with tolerance; missing, ties and repeated target timestamps are unmatched. Multiple references can match a target; no automatic one-to-one pairing or clock alignment.
- Real-source verification used an exact temporary complete-prefix copy of the currently truncated RSD mount, with no modification of original. See docs/rsd_decode_v1_11.md. Full original and GUI/Windows validation remain pending.

## v1.10 — Garmin RSD structural index (historical)
- Command: `.venv\\Scripts\\python.exe EchoDZPRO.py --index-rsd "C:\\Data\\Recording.RSD"` (Windows CMD). Prints a JSON summary, does not alter the source.
- Strict sequential index: zero-based offsets, record lengths, payload offsets and bytes, native time counter, channel/beam IDs, sample counts and raw status. Empty and unknown records are retained. Channel groups are not assumed to share frequencies or clocks.
- Checks file/header/footer signatures, enclosing field boundaries, truncated records, variable integers and a configurable 64 MiB packed index budget. Bounded I/O and cooperative cancellation. SHA-256 identifies the exact source. No partial index on error.
- Frequency, transducer metadata, calibrated depth/GPS, amplitudes and synchronization are v1.12; no real image import yet. Unknown metadata is not invented.
- Windows v1.09: user log reported 329 core and 25 Qt passes; six optional source/reference cases skipped, smoke OK. Visual acceptance remains pending. v1.10 Qt/Windows regression pending.
- The available RSD copy was truncated at byte 325415005. Independent scan found 66020 complete records. Full original acceptance pending; a temporary exact complete-prefix copy tests structural parsing without modifying the original.

## v1.09 — Integrated quality gate (historical)
- `Run_Tests.bat` now runs the core suite, Qt suite and GUI smoke test in separate processes. Stage limits: 900 s, 300 s, 30 s. A timed-out stage fails; the log includes stage exit codes. No silent passing of unavailable GUI tests.
- Set `ECHODZPRO_TEST_RSD`, `ECHODZPRO_TEST_TXT`, and `ECHODZPRO_MATLAB_REFERENCE` in CMD to include optional local data/reference tests. The supplied data are not bundled. Example: `set "ECHODZPRO_TEST_RSD=C:\\Data\\Recording.RSD"`.
- Cancellation on project save/load is cooperative via `CancellationToken` (checked between stages and during source hashing; the supplied decoder must implement its own internal cancellation).
- The integrated synthetic test uses a test-only adapter; production readers still pending. Scientific originals remain immutable.
- Windows correction and Qt lifecycle tests need a real Windows result. The v1.09 quality gate stays open until that result; production Garmin milestone v1.10 must not be declared accepted on these results.

## Corrección v1.07.1
- `ByteSource` conserva metadatos iniciales de ruta y descriptor por separado; mantiene ambas comprobaciones y detección de cambios.
- Las pruebas Qt limpian el estado de prueba mediante `before_close_func`; el aviso normal permanece.
- `Run_Tests.bat` genera `Validation_Log.txt` con trazas completas. En caso de error, adjuntar ese archivo.
- Aceptación Windows/Qt pendiente.

## Rediseño v1.07.2
- Selector superior dinámico con modalidad, canal, frecuencia conocida y archivo. View permite abrir las listas completas de perfiles y horizontes.
- File, Picking compacto, iconos vectoriales, navegación vertical lateral y barra inferior along-track. El slider se habilita al ampliar el eje longitudinal y conserva el otro eje; SideVu usa Y ascendente.
- Location Map reserva espacio sin mapa ficticio. Processing muestra ORIGINAL protegido. Export, Cut, Merge, Brush, Eraser y Flip son controles deshabilitados, no implementaciones.
- Se abre la aplicación sin datos: File > Open synthetic demo.
- IDs cortos en pruebas de detección para evitar nombres excesivos en Windows; los casos de prueba no cambian.
- La apariencia y las interacciones Qt aún requieren ejecución real en Windows.

## v1.08 — Processing and georeferencing
- Processing: add Gain (multiplicative) or Offset (additive); select a layer and use eye, lock, edit, move, delete and dedicated Undo/Redo. ORIGINAL remains protected. Layers apply in list order from ORIGINAL. Each channel has its own recipe and history.
- Fixed original display contrast for gain/offset preview. Evaluation only touches the bounded viewport and does not modify originals or fill NoData. General filters will require different evaluation strategies.
- `.echo` schema 2 stores processing recipes, supports reopening schema 1. Histories are session-only. Save/open still through core API, not File menu.
- Location Map shows the native XY track without basemap. Demo coordinates are synthetic local metres, CRS unknown. `geographic_track` provides explicit WGS84 transformation only for a compatible known CRS and units; not yet connected to UI.
- PyProj 3.7.2 added. Qt/Windows acceptance remains pending; do not treat the demo as a decoded acquisition.

## Instalación Windows x64

1. Instalar Python **3.13.5 de 64 bits**, con el lanzador `py`. Descomprimir el ZIP en una carpeta local con permisos de escritura.
2. Ejecutar `Start_EchoDZPRO.bat`. Crea `.venv` e instala dependencias solo si faltan o no coinciden. Requiere Tcl/Tk de Python. Si `.venv` usa otra versión, renómbralo primero; no se modifica in-place.
3. Opcional: cerrar el programa y ejecutar `Run_Tests.bat`. Para verificar la referencia MATLAB, configurar `ECHODZPRO_MATLAB_REFERENCE` con la ruta absoluta al ZIP de referencia.
4. En el programa, File > Open RSD importa uno o varios archivos. El visor conserva los ejes científicos y permite zoom, desplazamiento y selección de canales.
5. `Open_Qt_Designer.bat` abre `echodzpro/ui/main.ui`; el gráfico, docks, menús y acciones se crean en tiempo de ejecución. El archivo `probe.ui` se conserva para regresión.
6. `Build_Windows.bat` genera una distribución experimental onedir con PyInstaller; no se ha probado aún en Windows y no constituye una versión científica distribuible.

## Pruebas sin Qt (Windows o Linux)

Con Python 3.13.5 x64 en un entorno virtual:

```sh
python -m pip install -r requirements-core.txt
python -m pytest -v --ignore=tests/test_qt_probe.py --ignore=tests/test_qt_main.py
python EchoDZPRO.py --check
```

Para la suite completa instalar `requirements.txt` y ejecutar `python -m pytest -v`. En Linux sin pantalla se puede establecer `QT_QPA_PLATFORM=offscreen`. Los casos gráficos no ejecutados no se consideran aprobados. Los pins Qt y de empaquetado siguen siendo provisionales. Los pins científicos y de pruebas coinciden con los instalados durante la ejecución local; no se ha comprobado una instalación limpia.

`.github/workflows/validation.yml` configura pruebas del núcleo, Qt offscreen y empaquetado mínimo en Windows. Copiar el contenido del ZIP (incluida la carpeta oculta `.github`) al repositorio privado para activar CI. El flujo está preparado pero no se ha ejecutado en GitHub. No sube la referencia MATLAB privada; su comprobación es opcional mediante ruta local.

## Infraestructura de lectura v1.03

```sh
python EchoDZPRO.py --preflight recording.RSD profile.dat profile.sgy
```

Devuelve candidatos de formato y errores por archivo en JSON, sin Qt ni decodificación. `echodzpro.readers` incluye registro de formatos, lectura por bloques, ventanas mapeadas de solo lectura, caché SHA-256, límites configurables, progreso y cancelación cooperativa. Ver `docs/lectores_cache_v1_03.md` para contrato y límites (el presupuesto por bloque no equivale a un límite global de RAM).

## Modelo científico v1.02

```python
import numpy as np
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity

# Fixture sintético; el hash de archivo se calcula con from_file al disponer de fuente real.
import hashlib
source = SourceIdentity(hashlib.sha256(b'synthetic fixture').hexdigest(), 'seismic:0')
p = Profile(source=source, modality='Seismics',
            amplitudes=np.array([[0, 2], [3, 4]], dtype=np.float32),
            record_ids=[100, 105], amplitude_unit='unknown',
            sample_axes=[Axis('two_way_time', [0, .125], 'ms', 'record start')],
            coordinates=NativeCoordinates([10, 11], [20, 21], x_unit='unknown', y_unit='unknown'))
key = p.key_at(1)
q = p.take_traces([1, 0])
assert q.position_of(key) == 0
assert not p.amplitudes.flags.writeable
```

El contrato de arrays, unidades, identidad, NoData y límites se documenta en `docs/modelo_datos_v1_02.md`. C03 permanece implementado; C01/C02 registran avance parcial de infraestructura, pendientes de integración y aceptación final. La auditoría v1.00, la referencia MATLAB y los registros históricos se conservan.

## Estructura

- `echodzpro/domain/`: modelo científico independiente de Qt.
- `echodzpro/readers/`: infraestructura de lectura, preflight y caché sin Qt.
- `echodzpro/picking/`: catálogo inmutable de horizontes, edición y proyección por TraceKey.
- `echodzpro/projects/`: manifiesto versionado, persistencia de horizontes e historial por perfil.
- `echodzpro/ui/`: ventana común, estado de interfaz sin Qt, demo y archivos editables `.ui`.
- `tests/`: regresión acumulada, casos del modelo y pruebas GUI.
- `docs/`: hoja de ruta, instrucciones actualizadas, matriz de paridad, inventario y evidencia de validación.

Siguiente hito: v1.08, motor de capas y georreferenciación base, sujeto a resolución de pruebas gráficas. Antes de aceptar el núcleo integrado v1.09 debe resolverse el bloqueo Qt de v1.01.

## Modelo Multiple Picking v1.04

```python
from echodzpro.picking import PickingCatalog, Pick
catalog = PickingCatalog(p)  # p es el Profile sísmico del ejemplo anterior
catalog = catalog.add("Reflector").edit(2, [(p.key_at(1), Pick(.125, "manual", .01))])
values, provenance, uncertainty = catalog.project(2, p.take_traces([1, 0]))
```

El catálogo trabaja en TWT ms (Seismics) y profundidad m (Traditional/ClearVu), con huecos NaN al proyectar y procedencia e incertidumbre por pick. P1 RSD es fondo protegido; `edit_bottom` es su vía explícita de edición. SideVu queda bloqueado en el núcleo. Ver `docs/multiple_picking_v1_04.md`.

Pruebas opcionales con adquisiciones propias: definir `ECHODZPRO_TEST_RSD` y `ECHODZPRO_TEST_TXT` con rutas absolutas y ejecutar `python -m pytest -v tests/test_real_sources.py`. No se incluyen adquisiciones en el ZIP. El adaptador TXT de pruebas no constituye lector de producción.

## Proyectos v1.05

```python
from echodzpro.projects import Entry, Project, save_project, load_project
from echodzpro.picking import Pick
# profile debe provenir del archivo real source_path y tener su SHA-256.
# loader(path, source_identity, modality) es un adaptador de lectura de confianza.
session = Project([Entry.create("profile-1", source_path, profile)])
history = session.history()
history.apply("Add horizon", lambda c: c.add("Reflector"))
history.apply("Pick", lambda c: c.edit(2, [(c.profile.key_at(0), Pick(0.125))]))
history.undo()
history.redo()
save_project(session, "survey.echo")
reopened = load_project("survey.echo", loader)
```

La API todavía requiere un lector suministrado por el llamador (los lectores de producción están planificados en fases posteriores). El archivo `.echo` conserva el estado actual, no las amplitudes ni el historial de deshacer/rehacer. Ver `docs/proyectos_v1_05.md` para límites, reubicación y garantías. La interfaz permite comandos de horizonte; abrir/guardar proyectos desde File requiere lectores de producción y se mantiene pendiente.

## Canales dinámicos v1.06

El selector muestra únicamente entradas decodificadas suministradas al `Session.attach`. Una modalidad no es un canal: un archivo puede aportar un solo Traditional, solo ClearVu, varios Traditional con distinta frecuencia o canales SideVu independientes. La identidad usa SHA-256 de la adquisición y stream original. `ChannelInfo` admite frecuencia en kHz y lado SideVu únicamente cuando están confirmados; no los infiere del nombre. La metadata de frecuencia aún no se persiste en `.echo`; se incorporará con los lectores. Un candidato preflight nunca crea canales. Ver `docs/interfaz_v1_06.md`.

## Visor 2D v1.07

El núcleo `echodzpro.ui.viewer` es independiente de Qt. Renderiza ventanas de hasta 1024 muestras por 2048 trazas por defecto (16 MiB de matriz float64 de salida como máximo, no límite total de RAM). Al ampliar se recuperan las muestras originales visibles sin interpolación; las vistas reducidas seleccionan un representante por celda y pueden omitir detalles finos. No usar la vista reducida como exportación científica ni picking. SideVu tiene trazas ascendentes; las otras modalidades tienen trazas hacia la derecha y profundidad/TWT creciente hacia abajo. No se infiere profundidad a partir de TWT. Ejes no uniformes, con huecos, decrecientes o de una sola muestra usan índices explícitos; no se inventan escalas. El contraste inicial se calcula a partir de la vista general reducida y se mantiene al navegar. NoData se representa como NaN en la matriz de visualización; apariencia Qt por verificar. Cada canal recuerda su viewport durante la sesión. Ver `docs/visor_v1_07.md`.

## v1.19 — RSD datum settings
Open an RSD project, then select **Settings** in the top toolbar. Default source CRS: EPSG:4326 (interpretation). Enter a 2D geographic EPSG code in degrees or leave blank for unknown. Changes are saved with the RSD project; original coordinates and picks are unchanged. New schema 3 RSD projects are not readable by older releases. See docs/validacion_v1_19.md for pending audit and Windows checks.

## Workspace v1.19.6

The small map defaults to Satellite. Right-click to select Satellite, Street map or Track only. Online maps send visible tile coordinates to the provider; no sonar samples are sent. The Esri imagery is intended for authorized interactive viewing, not bulk retrieval/export. Check the provider terms for your use. Attribution is displayed below the map. The track remains visible without internet.

Drag the horizontal/vertical splitter handles to resize Location Map, History and Layers. Layers are shown bottom-aligned, ORIGINAL below the editable layers. History retains 20 actions; double-click an entry to restore the state after that entry, or use Ctrl+Z / Ctrl+Shift+Z. Import is the baseline, not an undoable copy of the previous acquisition. Opening a saved project starts an empty history. History is not stored in .echo. If an underlying command has been evicted by its memory budget, navigation stops with a warning. Unsaved edit protection remains active.


### Temporary disk storage

Set `ECHODZPRO_CACHE_DIRECTORY` to an existing writable directory on a local SSD
before starting EchoDZPRO to store decoded acoustic and seismic grids in temporary
files. The same setting applies to opening, appending and reopening projects.
`ECHODZPRO_MEMORY_MIB` sets the shared import budget in MiB (default 1024).
Allow temporary space for the decode and immutable copies of the active grid plus
its validity mask. The configured budget is an estimate for the importer and
does not cap the Windows working set or filesystem cache. Project manifests
continue pointing to the original recordings.

Mixed projects: use **3D > 3D viewer with SideVu projection...** to choose a loaded SideVu recording and its bottom reference without changing the active 2D profile. SideVu is shown on an approximate relative plane.

In the 3D viewer, **Export > Image PNG** saves the current viewport with a visible reference caption and imagery attribution. It is a visual image, not georeferenced data; use Scene archive for referenced 3D layers.

In a connected 3D viewer, use **↻ Refresh from 2D** to rebuild after project changes. Confirm the warning: the new scene does not transfer 3D-only camera, terrain, measurements or surfaces. The previous view remains open if preparation is cancelled or fails.
