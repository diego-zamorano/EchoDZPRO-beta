# v1.01.1 — Migración a Python 3.13.5

Intérprete real: CPython 3.13.5 Linux x86_64. NumPy 2.3.5, SciPy 1.17.0 y pytest 9.0.2 instalados y utilizados; pins del núcleo ajustados a los paquetes disponibles. No se verificó instalación desde cero. Se mantuvieron provisionalmente los pins Qt y PyInstaller; el intento `pip install --dry-run` de PySide6/PyQtGraph/pytest-qt no encontró una distribución de PySide6. La GUI no se puede validar localmente.

Comando ejecutado en v1.01.1 con `ECHODZPRO_MATLAB_REFERENCE` apuntando a la referencia original: `python -m pytest -q`. Resultado: **13 aprobadas, 0 fallidas; un módulo omitido (7 pruebas Qt no ejecutadas)**. `--version` identificó 1.01.1 y `--check --reference` verificó 101 requisitos, 948 módulos y 31 tipos de procesamiento, incluido hash exacto de referencia.

Configurado flujo CI en `.github/workflows/validation.yml` para Linux/Windows, core, Qt offscreen y smoke del empaquetado Windows. No se ejecutó en un repositorio remoto. No hay certificación gráfica ni paquete Windows. Por instrucción del usuario se procede al núcleo v1.02; se mantiene abierta la deuda de aceptación de v1.01.
