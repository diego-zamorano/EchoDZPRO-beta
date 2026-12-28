# Auditoría v0.66

Los proyectos conservan las posiciones verticales declaradas de navegación y SideVu y el nivel de agua, con referencia y procedencia explícitas y controles de compatibilidad de datum. Se advierte sobre elementos de escena o transformaciones que todavía no se pueden guardar. El recurso DEM se conserva junto al archivo `.echo`; mover ambos juntos.

Los cuatro filtros de dropout y la exclusión de Trace QC admiten rango de trazas con su contexto y máscaras protegidas. La herramienta independiente Remove Trace By — Waveform Similarity elimina trazas físicamente y no tiene el selector Apply to.

Se vectorizó la copia de triángulos completamente contenidos en el parche de detalle 3D. Las intersecciones de borde siguen recortándose sin unir huecos. En este computador, una prueba local del SEG-Y de Todos los Santos de 3.809 trazas y 3.920 muestras con FFT 100–700 Hz midió preparación y aplicación de un parche en 1,83 s antes y 1,08 s después, incluyendo espera de activación y sin IPC ni latencia completa de interacción; la mediana de las llamadas de render fue aproximadamente 11 ms. No implica la misma mejora en todos los equipos o datos.

Un ensayo con el perfil real de Todos los Santos, DEM Copernicus GLO-30, máscara WBM e imágenes Esri restauró el terreno y el perfil mediante el visor 3D empaquetado v0.66. El proceso principal de esta prueba corrió en Python de desarrollo; se verificó el hash del archivo original. Las pruebas de persistencia de los nuevos parámetros usaron escenas sintéticas de VTK.
