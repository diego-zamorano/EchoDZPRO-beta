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
