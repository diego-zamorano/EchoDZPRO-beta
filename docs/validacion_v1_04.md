# Validación v1.04

Entorno: Python 3.13.5 Linux; PySide6, PyQtGraph y pytest-qt no disponibles. Pruebas ejecutadas directamente con pytest y referencia MATLAB v3.122 verificada por hash. No se ejecutó MATLAB.

- Regresión previa: 122 casos aprobados.
- Nuevos casos Multiple Picking: 38 aprobados, fixtures sintéticos (incluye lote de 20.000 trazas).
- Dos pruebas opt-in con adquisiciones reales: RSD preflight/hash/ventana mmap; TXT adaptador independiente, 2.228 trazas × 3.920 muestras, 1.114 picks artificiales y proyección reordenada, amplitudes intactas. No son interpretaciones de campo ni lectores de producción.
- Qt: siete casos previstos no ejecutados por dependencia ausente. Empaquetado Windows no ejecutado.
- Datos privados no incluidos en el ZIP. Variables `ECHODZPRO_TEST_RSD`, `ECHODZPRO_TEST_TXT`, `ECHODZPRO_MATLAB_REFERENCE` permiten repetir pruebas.

La geometría de profundidad variable por ping no está validada en RSD. El modelo exige ejes físicos explícitos comunes. La aceptación integrada v1.09 queda abierta.
