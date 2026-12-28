# Experimental 3D navigation

3D > 3D navigation viewer opens a separate process and leaves the 2D view usable.
Version 0.60.58 contains experimental navigation, terrain, profile and interpolated-horizon views.
Clip curtain… creates a separate display layer within a user-selected native Z interval in meters, before placement and vertical exaggeration. The original remains available; interpolated cut edges are not measurements and cannot select an original trace. Measured bathymetric surfaces remain unimplemented.
See `referencias_interaccion_y_mapa_3d.md` for the user's OpendTect-inspired
interaction and 3D basemap requirements for subsequent increments.

Navigation vertices initially use a relative Z=0 display plane, which is not an elevation,
water level or vertical datum. Referenced navigation is transformed to a local
metric azimuthal equidistant frame centered on the active eligible acquisition.
Unknown metric XY is shown only for the active acquisition in its own local
frame; other unknown frames are not superimposed. Missing navigation breaks
the displayed lines. Other unresolved coordinates are omitted with a notice.
The viewer is a snapshot. Use Refresh from 2D to rebuild it after changes. Camera and vertical exaggeration transfer only when the local coordinate frame is unchanged; terrain, surfaces and measurements are not transferred.

Scene preparation is cancellable, uses a 256 MiB working-memory estimate, and
limits the display to 50,000 points while retaining the endpoints of each
continuous segment. This is a display-only reduction: original coordinates,
traces, amplitudes and picking are never modified. VTK runs in a child process;
failure of that process does not terminate the 2D application.

For scenes with more than three tracks, the legend shows the active profile and the number of other profiles; all remain listed in Scene Layers.

Right-click an individual layer to focus it or change visibility. In live scenes, curtain layers also offer clipping; native layer export remains available. Snapshot layers remain read-only.

Navigate… offers stepwise orbit, pan and zoom in live and reopened scenes. These actions move the camera only, preserving layer geometry and references.

Controls: left drag rotates, middle drag pans, wheel zooms, Reset camera returns
to the initial view. VTK 9.5.2 is distributed under its BSD license in
licenses/VTK.txt. The optional source dependency pins are in requirements-3d.txt.
Viewpoints… saves up to 20 named camera positions per open scene, including
vertical exaggeration. They are session-only and are not written to projects or
scene archives. A viewpoint can be recalled only while the same layers and
vertical references are visible; changing a placement or rebuilding the scene
invalidates the previous context. The existing single Save/Recall viewpoint
uses the same checks.
The optional, noninteractive X/Y/Z orientation marker follows the camera in
both live and reopened scenes. It shows directions only: Z refers to the
displayed layer's reference and does not establish elevation, depth or datum.

## Terrain and navigation

The development tree includes an experimental Scene Layers tree with per-track
visibility and opacity, and a local GeoTIFF terrain loader. The loader requires
an assigned horizontal CRS and known or explicitly selected vertical units.
Terrain cells touching missing elevations are omitted. A local RGB(A) GeoTIFF
can be sampled on the terrain; faces lacking reliable image coverage remain
neutral. Colours are sampled at terrain vertices and interpolated; this is a
visual preview, not full image resolution. Adjacent Copernicus tiles with
identical resolution and aligned border grids are joined using display
triangles between valid pixel centres; cells touching NoData remain empty.
Incompatible borders remain open with a warning. Four-tile corners are joined
only when all four grids align and all four corner elevations are valid. This
joining adds no elevation measurements.
Terrain and the relative navigation plane are shown separately until the user
supplies a documented common vertical datum and a height. This places all
navigation and seismic zero-time positions on one uniform display plane; it is
not measured elevation per trace and does not establish a water level. The
terrain datum is locked to EGM2008 for Copernicus. A new terrain clears the
placement. Terrain is not bathymetry.

The experimental viewer can also request a bounded Copernicus GLO-30 DEM, with
GLO-90 fallback, after the user accepts both dataset licences. Only tile IDs
are sent to the provider; downloads use a cache and can be cancelled. Esri
satellite imagery is requested by default for terrain with a geographic CRS.
If imagery is incomplete or unavailable, the DEM remains usable without it.
The scene shows attribution and reports unavailable DEM tiles as gaps. Esri
imagery is sampled at DEM vertices, not rendered at its original resolution.
Copernicus is a surface model with heights relative to EGM2008, not a
water-bottom model. Esri returned two opaque tiles in a live Dickson-area
request. A public Copernicus tile and Esri imagery were also checked with a
synthetic scene in a public location; this does not establish the datum of a
user's profile. See `validacion_dem_publico_06037.md`.

The independent seismic curtain builder has been checked against the first
32 traces of a real Dickson Bubbles TXT, including the source hash, mask,
coordinate projection and constant-velocity time-to-depth conversion. This is
a geometry test, not geological validation. Experimental seismic curtains are
shown as separate layers with the configured constant velocity and ORIGINAL
or PROCESSED amplitudes, with a symmetric display-only colour clip. An explicitly configured two-velocity model is supported when an eligible bottom picking is present; missing inputs cause the affected product to be omitted with a notice.
The complete 3,920 by 2,037 sample Dickson profile generated one 9,936-vertex
curtain snapshot in 1.26 seconds on the development machine; this includes file
reading and preparation, not 3D rendering or a general performance guarantee.

Development verification: 131 3D tests passed with native VTK and real RSD,
seismic, GPR and airborne inputs configured. The 2D regression had 1,498
passes, 76 skips and two version-identity failures; those two passed after the
version metadata was synchronized. The frozen Windows executable opened and
closed a synthetic multi-modality 3D scene. These results do not validate real
Copernicus data in the integrated viewer, physical vertical alignment or a
complete 3D release.

## Expanded views in 0.60.2

Seismic processing stacks now produce a separate, display-only processed
curtain using the same full-trace/grid evaluation used by Cut. ORIGINAL is
retained; when both exist, the processed curtain is initially visible. Disk
use and cancellation are bounded, and the acquisition remains unchanged. A
full real Dickson profile with FFT band-pass was checked against source hashes;
the reduced curtain was also compared to independent full-trace filtering.
Picking horizons are projected as separate line layers without interpolating
across missing picks or navigation. Hidden horizons remain available but hidden.

GPR curtains use the configured velocity and bistatic offset. With known time
zero they represent relative estimated depth. With unknown time zero and zero
offset they instead show instrument-relative equivalent distance, explicitly
labelled as not physical depth; that mode is isolated from terrain and other
layers. Its default palette is grayscale with black for high amplitude. A real
Cipreses TXT was checked through VTK and its hash remained unchanged. Airborne
radar is shown on a separate signed instrument-time-equivalent plane: it is not
physical depth or a topographic correction. The stored axis is the provisional
default; adding ReflexW header delay requires an explicit documented hypothesis
in Settings > Airborne 3D timing. Both modes were tested using 32 traces of a
real CIPRE recording, without changing the file. The viewer can prepare a
SideVu projection of both sides using recorded bottom or a selected picking. In mixed projects, 3D > 3D viewer with SideVu projection allows choosing the recording without changing the active 2D profile;
it is isolated on an arbitrary flat plane unless the user declares a documented
height and common vertical datum for overlay on terrain. It must not be
interpreted as a measured bathymetric surface. It preserves the selected 2D palette and marks
the applied processing, raster resolution and legacy decoding limitations.
Traditional and ClearVu are shown as isolated acoustic-range curtains, using
the 2D display palette and per-ping range. Acoustic range is not asserted to be
physical depth; the legacy 3-byte intensity interpretation is labelled.
The 3D vertical exaggeration control scales display geometry uniformly without
modifying acquisition coordinates or the declared vertical reference. The
Measure 3D tool uses physical coordinates, compensates for display exaggeration,
and only joins endpoints with matching declared reference frames. Measurements
on estimated geometry inherit its limitations and are cleared on scene changes. A completed measurement remains visible when vertical exaggeration changes; an unfinished two-point selection is cancelled.
Up to 200 completed measurements can be displayed together. Clear measurements removes them from the current view; scene changes that can invalidate their reference also clear them. Scene archives retain the visible measurements as read-only geometry.
GPR horizons with an explicit time zero can be interpolated from two distinct profiles as an estimated relative-depth surface. The layer records velocity, time zero and antenna separation. Horizons with unknown time zero cannot form this surface. A common vertical placement remains a user declaration, not a datum conversion or proof of geological equivalence.
These features remain experimental; see the 0.60.2 audit for open limitations.

## Surface intersections

Cross-profile segments that intersect in XY are split at a shared interpolated
vertex when their linearly interpolated Z values agree within 1e-9 m.
Conflicting crossings and overlapping collinear segments are rejected rather
than averaged; choose or edit compatible horizons before retrying. The added
vertex is interpolated, not a measurement. Work and point counts are bounded;
cancellation is checked during the intersection search. These checks do not
validate the shared interpretation or detect every unsupported surface face.

## Surface sections

Surface interpolation excludes edges that join non-consecutive, unshared points of the same input line, reducing shortcuts across bends. Shared intersection vertices are exempt. This conservative restriction may create additional gaps and does not identify every unsupported triangle or establish geological equivalence.

Select one or two visible terrain or interpolated surfaces in Scene Layers, choose Extract section, then click two points on the selection. A nonmodal preview samples 501 points on each surface's existing triangular faces. A terrain/surface comparison requires a documented common vertical placement; no datum conversion or geological equivalence is inferred. Missing coverage and conflicting overlapping faces remain blank independently for each surface; intervals are joined only if the underlying faces continuously support them within numerical tolerance. Export CSV records local metric coordinates, their origin when CRS is unassigned, each vertical reference, provenance and quality flags. CSV export creates a new file and does not overwrite an existing file. The section is an interpolation of a display mesh, not a new measurement, and terrain is not bathymetry.

When comparing two relative surfaces, matching reference descriptions do not prove that their vertical zeros coincide. The viewer asks the user to confirm their common zero for each comparison and records that declaration in the exported CSV. A surface without an applied placement on the terrain reference cannot be compared with the terrain, even if another scene layer has a placement.

## Recorded RSD bottom (experimental)

3D > 3D viewer with recorded RSD bottom allows selecting one Traditional or ClearVu channel per recording. Before display, the user must confirm that the recorded values represent depth below the transducer. The resulting lines use the transducer as vertical zero; no water level, transducer draft, datum, or absolute elevation is inferred. Missing bottom and navigation values remain gaps, including when data are decimated. The original recordings and pickings are not modified.

Recorded bottom is displayed in an isolated relative-reference group by default. After satellite imagery has loaded, **RSD + satellite (relative)** offers a user-confirmed visual overlay on an arbitrary transducer-relative plane. The image is not terrain, bathymetry, water level or an absolute datum. The user must evaluate whether the relative zeros of multiple recordings are compatible; no draft or inter-recording height difference is inferred. The confirmation is recorded in exported visible-layer provenance and the image caption. The satellite plane cannot be used as a measurement target. Loading imagery asynchronously preserves an already visible recorded-bottom group. An estimated surface can be interpolated from at least two selected recordings only after the user confirms that their transducer zero and water level are comparable. This declaration does not make the result an absolute bathymetric surface. Surface sections inherit the same limitations. Refreshing the scene requires the interpretation to be confirmed again.

With a DEM loaded, select a recorded-bottom line and choose Place RSD bottom. The dialog requires a documented constant transducer elevation for that recording and identical stated terrain and transducer datums. It creates a separate placed line alongside the terrain, preserving gaps and the original relative line; it performs no datum conversion. Changing the DEM removes placed lines and requires a new declaration. A constant height does not represent per-ping platform motion. Two or more placed lines from distinct recordings can form an interpolated surface after explicit confirmation of common datum and interpretation; each line retains its own declared elevation and provenance. Replacing a placed line removes surfaces derived from that line so they cannot silently become stale; surfaces based on other recordings are retained. The resulting surface is an estimate and can be compared in section to its DEM; it does not establish the reliability of the input heights or the geological interpretation.

When both terrain and placed recorded bottom are visible, Measure 3D can join them in their user-declared common datum. The measurement records the provenance of both endpoints and removes display exaggeration from its metric result. It inherits the model and constant-height assumptions of the selected endpoints; no accuracy or datum conversion is inferred.

A user-documented water level can also be displayed with terrain and placed RSD bottom when all are explicitly assigned the same datum and the level is linked to the current DEM. This works whether the water level or bottom placement is entered first. The water level is a bounded horizontal reference plane, not a measured shoreline; its height is never inferred from sonar, terrain, or the transducer. Changing the DEM invalidates that association.

Select profile can identify a recorded-bottom line, including a placed line, and return to the associated 2D recording. A clicked continuous line interval carries its source trace indices; the 2D view centers only when that interval maps unambiguously to valid original navigation. Interpolated surfaces are not selectable as individual recordings, and gaps are never crossed to guess a trace.

The numerical pipeline was exercised with recorded bottom and navigation from 12MAR24-1523-01.RSD and 12MAR24-1452-01.RSD; source hashes were unchanged. The test used fictional constant transducer elevations and an intentionally permissive edge limit solely to exercise geometry. It does not validate the surface as bathymetry, the selected bottom convention, or real-world vertical alignment.

Two additional 3D tests used the user's manual `.epick` after verifying its native fingerprint against `Dickson2018-11-21_17-29-46to18-20-09_cut2.txt` (6,497 traces). Despite its filename, that picking does not match the `18-36-55to18-53-42` TXT. The tests cover the manual horizon, an explicitly synthetic parallel line and a two-velocity curtain; input hashes remained unchanged. This is a numerical and identity check, not geological validation.

## Exporting images

Export > Image PNG saves the complete visible VTK viewport at up to 2× render scale, with a visible reference caption and applicable Esri attribution. The PNG is an illustration, not a georeferenced dataset. Export > Scene archive stores the display geometry and reference metadata separately.

New scene archives retain per-layer imagery and DEM attribution. Their read-only viewer displays the credits for visible layers and updates them when layer visibility changes. Older archives without attribution metadata remain readable; their missing attribution cannot be reconstructed reliably from the archive alone.

For an unassigned local metric frame, VTP and scene-archive metadata document the original XY offset needed to recover source coordinates. If that origin is unavailable, export is refused rather than presenting shifted coordinates without their reference. Existing exported files are not retroactively corrected.
