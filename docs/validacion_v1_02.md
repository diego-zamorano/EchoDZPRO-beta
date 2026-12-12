# v1.02 — Registro de validación

## Ejecución real

Entorno: Linux x86_64, CPython 3.13.5, NumPy 2.3.5, SciPy 1.17.0, pytest 9.0.2. Se ejecutó la implementación Python entregada, no una traducción ni simulación externa. Los datos son fixtures sintéticos, no adquisiciones reales.

| Comprobación | Resultado |
|---|---|
| `ECHODZPRO_MATLAB_REFERENCE=/mnt/data/SonarDZPRO_v3_122.zip python -m pytest -q` | 69 aprobadas, 0 fallidas, 1 módulo omitido (7 casos gráficos) |
| Regresión acumulada v1.00/v1.01.1 | 13/13 aprobadas |
| Modelo científico v1.02 y matriz de paridad | 56/56 aprobadas |
| `python EchoDZPRO.py --check --reference ...` | 101 requisitos, 948 módulos, 31 tipos; referencia exacta verificada |
| `python EchoDZPRO.py --version` | EchoDZPRO 1.02 |
| `python -m compileall -q echodzpro tests EchoDZPRO.py` | Aprobada |
| `python EchoDZPRO.py --smoke-gui` | No superada: código 2; falta PyQtGraph |
| Instalación limpia, Qt (ventana/teclado/clic/rueda/render/cierre/proceso), CI remoto y ejecutable Windows | No ejecutados |

Se comprobaron las cuatro modalidades; identidad SHA-256 y separación de streams; enteros de alta precisión; endian y dtype originales; mutación de entrada, vistas, máscara y ejes; NoData; CRS no supuesto; unidades incompatibles; ejes y dimensiones inválidas; selección y orden con claves persistentes; y matriz sintética de 512 × 2048 muestras con comprobación de las 2048 claves. El ensayo no establece rendimiento de adquisición real ni es un benchmark de RAM.

Estado: criterio de v1.02 del núcleo in-memory superado con fixtures. C03 implementado a nivel de modelo; validación de lectores y adquisición real pendiente de hitos posteriores. Aceptación gráfica v1.01 no superada; se mantiene abierta por autorización de avanzar con v1.02. No se ejecutó MATLAB. Las dependencias Qt/Windows siguen provisionales. No se implementaron picking, lectores ni 3D.
