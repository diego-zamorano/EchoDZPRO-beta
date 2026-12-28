# Auditoría v0.60.98

El wiggle incorpora un marcador sincronizado con el cursor del perfil y la opción de mostrar la traza completa o seguir el intervalo de muestras visible. En SideVu se usa el rango transversal de muestras y no el eje de avance. En tiempo relativo a superficie, la posición se convierte a tiempo de instrumento para corresponder al eje del wiggle. Se evita reiniciar el cálculo al mover el cursor dentro de la misma traza.

Las pruebas cubren sincronización de marcador y zoom, SideVu, conversión de referencia de tiempo, procesamiento FFT y datos reales. La compilación no se ha probado en otro equipo.

Regresión: 101 pruebas aprobadas, incluidos controles GUI y perfil sísmico real filtrado.
