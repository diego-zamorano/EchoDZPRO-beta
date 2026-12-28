# EchoDZPRO 0.60.61 — búsqueda en árbol 3D

El panel de capas incorpora **Find layers…**, disponible en escenas activas y
guardadas. La búsqueda ignora mayúsculas y filtra nombres de capas y grupos;
buscar un grupo muestra sus hijos. Al limpiar el texto se recupera la expansión
previa. Las capas añadidas mientras hay una búsqueda se vuelven a evaluar.

Filtrar el árbol no cambia la visibilidad 3D, opacidad, cámara ni geometrías.
Las filas ocultadas por la búsqueda se deseleccionan para que no intervengan en
operaciones posteriores. Los controles de visibilidad de un grupo siguen afectando
a todas sus capas, incluso las que estén ocultas por el filtro.

En este equipo, para 250 trayectorias sintéticas, la mediana desde cambiar el
texto hasta ver el resultado fue 118,6 ms y el máximo 133,4 ms, incluidos
100 ms de espera para agrupar pulsaciones. No mide el movimiento del ratón ni
constituye una comparación con OpendTect. El visor 3D sigue siendo experimental.

Regresión: 33 pruebas aprobadas; las dos pruebas inicialmente omitidas por no
tener rutas de datos configuradas aprobaron después con archivos RSD y sísmicos
reales. Esas pruebas incluyen verificación de hashes de los archivos originales.
