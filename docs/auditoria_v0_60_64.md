# EchoDZPRO 0.60.64 — indicador de tipo de archivo

El selector de la visualización principal utiliza fondo e ícono diferentes para
Seismics, Traditional, ClearVu, SideVu, GPR y Airborne radar. Los símbolos son
dibujos originales sencillos y las combinaciones de texto y fondo tienen contraste
de al menos 4,5:1. Los colores de sísmica y radar siguen la familia de colores
de los recorridos del mapa; las variantes de sonar distinguen sus tres modos.

El cambio es visual: no altera las modalidades, los filtros del selector, la
selección de archivos, los datos científicos ni los colores de los perfiles.

La regresión de selección, ventana principal y contraste de picking aprobó
89 pruebas en Windows; incluye el cambio entre tipos y la renderización de los
seis íconos. La vista previa se puede generar con
`diagnostics/preview_modality_indicator.py`.
