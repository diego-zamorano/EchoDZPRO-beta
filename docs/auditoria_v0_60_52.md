# EchoDZPRO 0.60.52 — recorte de cortinas 3D experimental

La opción Clip curtain… crea una capa visual recortada en Z nativo, antes de
la colocación y exageración vertical. El original permanece intacto; los
bordes interpolados no son mediciones. Para seleccionar una traza debe
utilizarse la cortina original. La procedencia se conserva en la exportación.

Se ejecutaron 56 pruebas de recorte, integración 3D, medición y exportación,
incluyendo un RSD y un TXT sísmico reales con verificación de hashes. Las
comprobaciones de radar y de colocación con exageración son sintéticas. Una
falla de selección reproducida también en 0.60.51 se debió a una suposición
del test sobre el punto interceptado; el test actualizado sigue exigiendo
una traza no ambigua. El recorte no valida interpretación geológica. La
cancelación ocurre entre operaciones VTK. Visor y funcionalidad experimentales.
