# Auditoría v0.62

La etiqueta visible de modalidad sísmica cambia a Acoustic Seismics en el selector y File Info; la modalidad interna y los proyectos conservan su identidad. Las pruebas incluyen selección y mapas de tipos mixtos.

Se verificó la deconvolución predictiva con GPR real de Cipreses y radar aéreo ReflexW; en ambos se preservaron máscaras y archivos de origen. Una prueba sísmica se documenta separadamente; la reducción de energía no constituye por sí sola identificación de múltiplos.

Prueba exploratoria sísmica: perfil bp_trz_2024-01-19_12-45-06_merged.sgy, trazas 4951–5250, 8000 Hz. Base FFT 100–700 Hz con transición 10%; predictiva con operador 8 ms, retardo 85 ms y carga 1%. Escala de color común. RMS de ventana 155–185 ms: 99,86 a 93,04 (−6,8%); ventana 70–100 ms: 661,99 a 527,42 (−20,3%). La línea en 170 ms es solo una hipótesis a 2×85 ms, no identifica un múltiplo. El filtro atenúa más la ventana del reflector principal en este ensayo, por lo que no demuestra una supresión útil y selectiva de múltiplos. SHA-256 de la fuente sin cambios.

Regresión de la etiqueta y filtros: 99 aprobadas y una omitida por archivo opcional no configurado. Validación previa de radar: 75 aprobadas y 3 omitidas, con pruebas compartidas.
