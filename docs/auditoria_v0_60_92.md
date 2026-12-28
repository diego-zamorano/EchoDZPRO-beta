# Auditoría v0.60.92

Merge numera por orden de selección y admite invertir tramos de sísmica y radar; actualiza muestras, máscaras, GPS, tiempos, fuentes y, en sísmica, pickings y anotaciones. La inversión sísmica requiere SEG-Y, con su archivo auxiliar. La inversión RSD no está habilitada, pues su formato conserva canales y registros temporales sincronizados. No se altera ninguna fuente.

Mute Above comparte el formulario de Mute Below, con tiempo o picking y transición directa, lineal, coseno o exponencial. El menú deja de ofrecer Top Mute; las capas existentes siguen admitidas. La vista 3D comienza con navegación y nombres ocultos, con controles para activarlos.

Regresión integrada: 311 pruebas aprobadas, 5 omitidas por falta de configuración de archivos distintos. Se incluyó lectura de vuelta de una unión invertida con dos TXT reales de Todos los Santos y comparación de muestras, máscara, coordenadas, UTC, IDs y hashes de las fuentes. RSD inverso no validado ni admitido; radar inverso comprobado con fixture sintético.

Visor 3D: 28 pruebas aprobadas y 2 omitidas sin archivos reales adicionales; otras 28 aprobadas y 1 omitida. Se observó el aviso conocido de desconexión de señales de pyqtgraph al cerrar las ventanas de prueba. No se probó en otro equipo.
