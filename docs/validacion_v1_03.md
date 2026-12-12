# v1.03 — Registro de validación

Linux x86_64, Python 3.13.5, NumPy 2.3.5, SciPy 1.17.0 y pytest 9.0.2. Ejecución de la implementación Python real, con archivos sintéticos escritos en disco. No se ejecutó MATLAB ni se utilizaron adquisiciones reales.

| Comprobación | Resultado |
|---|---|
| `ECHODZPRO_MATLAB_REFERENCE=/mnt/data/SonarDZPRO_v3_122.zip python -m pytest -q` | 122 aprobadas, 0 fallidas, un módulo omitido (7 casos Qt) |
| Regresión acumulada hasta v1.02 | 69/69 |
| Nuevas pruebas de v1.03 | 53/53 |
| `python EchoDZPRO.py --check --reference ...` | 101 requisitos, 948 módulos, 31 tipos, referencia verificada |
| `python EchoDZPRO.py --version` | EchoDZPRO 1.03 |
| `python -m compileall -q echodzpro tests EchoDZPRO.py` | Aprobada |
| `python EchoDZPRO.py --smoke-gui` | Fallo de entorno: falta PyQtGraph |
| Qt, CI remoto, instalación limpia y empaquetado Windows | No ejecutados |

Casos: preflight de cuatro formatos, extensiones engañosas, endian, datos truncados y radar explícito, formatos ambiguos, resumen batch, CLI JSON, cancelación, límites de rango y bloque, lectura normal y mapeada con offset no alineado, dtype y endian de ventanas NumPy, identidad SHA-256, detección de modificación de fuente, cuota, espacio libre insuficiente simulado, bloqueo de escritor, corrupción de caché, cancelación durante hash/copia/commit, excepción callback, fallos simulados fsync/rename y limpieza. Prueba real de E/S con 64 MiB de bytes sintéticos verifica hash, caché y lectura mapeada; límite de 8 MiB de asignaciones Python en tracemalloc, no RSS.

Ensayo local adicional de 128 MiB de bytes sintéticos, bloques de 1 MiB, una corrida: hash 0.095 s, store de caché (incluye hash, copia y fsync) 0.284 s, reverificación 0.101 s. Pico tracemalloc 4.00 MiB incluye lectura mapeada y construcción de referencia de comparación; no mide RSS ni page cache. Resultados de este entorno, no benchmark Windows ni de archivos científicos reales.

Estado: infraestructura del hito v1.03 validada en este entorno. C01/C02 siguen pendientes de integración y aceptación de formatos/adquisición reales. Profile continúa en RAM; no se afirma que perfiles arbitrariamente grandes puedan abrirse sin limitación. No se incorporaron decodificadores, picking, procesamiento o 3D. Deuda Qt v1.01 permanece abierta.
