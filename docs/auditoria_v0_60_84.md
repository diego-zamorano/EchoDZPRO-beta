# EchoDZPRO 0.60.84

- Las mediciones A–B, su borrado y el movimiento de extremos se registran en el historial de la sesión, junto con pinceles y waypoints. Ctrl+Z deshace y Ctrl+Shift+Z rehace.
- Las pruebas de historial usan perfiles de demostración, incluido SideVu sintético; en ese caso se reemplazó el cálculo de distancia porque el perfil de demostración carece de fondo registrado. La física de medición se comprueba aparte en las pruebas de dominio.
- El historial de mediciones es temporal y mantiene el límite general del historial. No se modifican los archivos originales.
- Esta revisión no cambia el alcance ni las limitaciones 3D indicadas en la auditoría 0.60.83.
