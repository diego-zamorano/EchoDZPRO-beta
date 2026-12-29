# EchoDZPRO (beta)

Developed by Diego Zamorano and Dr. Andrés Rivera, Universidad de Chile.

EchoDZPRO is a portable Windows application for viewing, processing and interpreting sonar, acoustic seismic and radar profiles in 2D and 3D.

[Download EchoDZPRO v0.76 for Windows](https://github.com/diego-zamorano/EchoDZPRO-beta/releases/tag/v0.76)

Extract the ZIP and run `EchoDZPRO_v0.76.exe`. Keep the `_internal` folder alongside the executable.

## Supported input formats

- Garmin sonar recordings (`.rsd`), including Traditional, ClearVü and SideVü channels where available.
- Acoustic seismic recordings including SEG-Y (`.sgy`, `.segy`, `.seg`), supported text and binary recordings (`.txt`, `.dat`, `.bin`, `.par`), and supported ReflexW paired files (`.??t`, `.??r`).
- Ground radar text (`.txt`) and supported airborne radar recordings (`.ad1.bin`, `.ad2.bin`).

Compatibility depends on the file variant, channel and available metadata. The 3D viewer is experimental.

## Examples

Profile viewer

![EchoDZPRO profile viewer](images/profile.png)

3D visualization of acoustic seismic profiles

![EchoDZPRO 3D viewer](images/3d-view.png)

