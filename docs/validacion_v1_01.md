# v1.01 — Registro de aceptación

Estado: **candidata no aceptada (bloqueo de entorno)**. La v1.00 permanece como inventario aprobado en sus comprobaciones, no como validación de MATLAB. El archivo de referencia no se modifica. Se conserva la matriz de paridad de v1.00, ya que no se implementó ninguna función científica nueva.

## Cambios

- Lanzador v1.01 con CLI de inventario conservada, arranque gráfico y modo `--smoke-gui`.
- Diseño editable Qt Designer, PySide6/QUiLoader, PyQtGraph ImageItem de 64×128 muestras sintéticas de solo lectura; flechas, rueda, clic, reinicio y cierre.
- Versiones propuestas fijadas de dependencias de ejecución, pruebas y empaquetado; no se presentan como un lock verificado con hashes.
- Scripts Windows x64 para entorno virtual local, pruebas, diseñador y PyInstaller mínimo (onedir); ningún binario entregado.
- 7 pruebas Qt previstas (ventana, teclado, clic, rueda, render real, cierre, terminación de proceso), más 5 pruebas no Qt y 8 regresiones de inventario.

## Ejecución real

Entorno disponible: Linux x86_64, Python 3.13.5, pytest 9.0.2. No equivale a la configuración objetivo Python 3.12 x64 Windows.

| Comprobación | Resultado |
|---|---|
| `uv python install 3.12.12` | Bloqueada: DNS no permite descargar CPython. |
| `pip install --dry-run PySide6==6.8.3` | Bloqueada: no se obtuvo una distribución del repositorio. |
| `pytest -v` con `ECHODZPRO_MATLAB_REFERENCE` | 13 aprobadas, 0 fallidas, 1 módulo omitido (7 pruebas Qt sin ejecutar). |
| Regresión v1.00 incluida en las 13 | 8/8 aprobadas; identidad de versión actualizada. |
| Pruebas no Qt nuevas incluidas en las 13 | 5/5 aprobadas: identidad, XML, versiones fijadas, argumentos incompatibles, error de dependencia. |
| `compileall` | Aprobada: sintaxis Python, no valida ejecución Qt. |
| `EchoDZPRO.py --check --reference ...` | Aprobada: 101 requisitos, 948 módulos y 31 tipos de procesamiento; referencia exacta verificada. |
| `EchoDZPRO.py --version` | EchoDZPRO 1.01. |
| `EchoDZPRO.py --smoke-gui` | No superada: código de salida 2, PyQtGraph no instalado. La GUI no se ejecutó. |
| Qt Designer, instalación completa, pip check del venv objetivo, empaquetado y prueba Windows | No ejecutados. |

No se ejecutó MATLAB ni se procesaron archivos científicos de adquisición. No se han comprobado los pins, el comportamiento real del diseño `.ui` en QUiLoader, ni los eventos y render en Qt. Los test preparados no constituyen evidencia de aprobación.

## Puerta de calidad

1. Instalar Python 3.12 x64 y todas las dependencias fijadas en un venv limpio; comprobar imports y `pip check`.
2. Ejecutar las 20 pruebas con la referencia original y sin omisiones, en el entorno objetivo. Verificar render, teclado, rueda, ratón y cierre sin procesos residuales.
3. Abrir el archivo en Qt Designer y verificar la ventana en Windows. Construir y probar el empaquetado mínimo Windows cuando haya acceso. Si falla, corregir antes de certificar el paquete.
4. Registrar versiones efectivamente instaladas y resultados; corregir cualquier fallo crítico antes de v1.02. No introducir lectores, picking ni 3D todavía.
