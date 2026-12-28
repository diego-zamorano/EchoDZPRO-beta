# Extensión aprobada de la hoja de ruta 2D

Para los siguientes hitos 3D, conservar también las referencias de interacción
inspirada en OpendTect y mapa base documentadas en
[`referencias_interaccion_y_mapa_3d.md`](referencias_interaccion_y_mapa_3d.md).

El 13 de diciembre de 2026 el usuario confirmó incorporar GPR y radar aéreo antes del visor 3D y preservar la candidata v0.49 RC1. Esta decisión sustituye la exclusión de radar 2D del requisito X01 en el desarrollo posterior. Los ZIP de RC1 conservan el inventario y alcance históricos. No se autoriza por extensión Glacier Model ni una interpretación automática de datum o espesor.

Se conservan los identificadores de requisitos del manual. La numeración de versiones que sigue organiza las entregas posteriores y no renumera los hitos históricos del inventario.

| Versión | Evidencia requerida |
|---|---|
| 0.50 | GPR TXT. Palabras con signo, registros concatenados, GPS interno, identificadores originales, máscara de faltantes, eje en ns y apertura verificable sobre Cipreses. |
| 0.51 | Vista GPR, navegación y mapa. Separar tiempo instrumental, tiempo cero y profundidad. Sin usar automáticamente velocidades sísmicas. |
| 0.52 | Procesamiento reversible GPR. Unidades de radar, control de ventanas y filtros mediante señales conocidas. |
| 0.53 | Horizontes, picking y referencias en radar. Conservar huecos, roles y procedencia al guardar y reabrir. |
| 0.54 | Exportación y regresión de GPR con trazabilidad y relectura. |
| 0.55 | Canales BIN AD1 y AD2. Confirmar geometría y evitar asociación GPS por tamaño. |
| 0.56 | ReflexW aéreo .00R y .00T. Conservar extremos del tiempo, coordenadas nativas y metadatos de cabecera. |
| 0.57 | Navegación, elevación y separación del tramo de aire con referencia explícita y reversible. |
| 0.58 | Procesamiento, interpretación y exportación de radar aéreo con pruebas de geometría y unidades. |
| 0.59 | Candidata 2D conjunta. Auditoría real, regresión RSD y Seismics, distribución Windows, aceptación antes de 3D. |
| 0.60 a 0.69 | Mantener el orden de los hitos históricos 1.50 a 1.59 para el visor 3D opcional tras la aceptación 2D. |
| 0.70 | Integración y auditoría general. |

Los informes de campaña son evidencia sobre los conjuntos identificados. Las frecuencias, tiempos, coordenadas y velocidades de una campaña no constituyen valores universales. Mantener los datos de campo y sus informes fuera de los paquetes públicos.
