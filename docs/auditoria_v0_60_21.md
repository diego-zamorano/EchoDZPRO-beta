# v0.60.21 — Referencia explícita de nivel de agua en 3D

`Water level…` añade un plano horizontal de referencia a partir de una cota en metros, un datum vertical y una fuente con su fecha u hora, suministrados por el usuario. El plano se extiende alrededor de las trayectorias únicamente para visualización: su borde no es la costa, su interior no delimita la masa de agua y no representa batimetría. No se establece automáticamente que la navegación, el transductor o la proyección SideVu estén en ese nivel.

La capa se oculta frente a referencias verticales incompatibles. Puede coexistir con la navegación o SideVu solo si sus planos ya fueron referenciados explícitamente al mismo datum. Para mostrarla con un DEM, el usuario debe activar esa opción y verificar que los datums coinciden; al cambiar el DEM se debe confirmar de nuevo. Las referencias del terreno previamente documentadas no pueden contradecirse mediante esta herramienta. No se realiza ninguna conversión de datum ni se modifica ningún dato de adquisición.

La capa admite opacidad y exageración visual y conserva su cota original, datum y procedencia en la escena exportada. No se usa como superficie para medición. El visor sigue siendo experimental y la cota de agua indicada requiere verificación independiente.

## Validación

- Batería 3D: 244 pruebas aprobadas en Windows, incluidos casos con archivos reales. Una advertencia de desconexión de señal de PyQtGraph apareció al finalizar sin provocar fallos.
- Regresión 2D: 96 pruebas aprobadas y una omitida por depender de un ZIP histórico.
- Prueba adicional con RSD real: 10 pruebas aprobadas, con cota sintética y verificación de que no cambió el archivo original. No representa una medición del lago.
- Ejecutable portable: comprobación automatizada de apertura de escena, cursor y cierre limpio; verificación Windows y GUI básica aprobadas. La herramienta de nivel de agua no se probó manualmente en el ejecutable ni en otro equipo.
