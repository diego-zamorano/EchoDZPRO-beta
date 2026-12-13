# v0.48 — beta Windows x64

Se ejecutaron 862 pruebas acumuladas sin omisiones en 210,10 s en el entorno de desarrollo. La compilación se hizo aparte con Python 3.13.5 y PyInstaller 6.12.0. Se corrigieron omisiones de numpy._core._exceptions y scipy._cyutility. El script de compilación y el flujo CI comparten la configuración. El flujo remoto no se ejecutó.

En Windows 10.0.26300.10253 el ejecutable verificó el inventario de 101 requisitos, 948 módulos y 31 filtros sin requerir el ZIP MATLAB. Pasaron el pasabanda, la proyección UTM 18S, la relectura GeoTIFF y el ciclo de apertura y cierre de Qt. El mismo verificador pasó desde la copia extraída del ZIP con PATH limitado a Windows. Los resúmenes JSON de los tres RSD y del TXT de Dickson coincidieron con el lanzador Python mediante tests/verify_frozen.py. Se conservaron los hashes de entrada. El resumen RSD cubre metadatos e índices.

El ZIP binario contiene 1015 archivos y ocupa 160906756 bytes. Su SHA-256 es 77AE6D1426ADA02144C107C83A171DC415073AAFFF05B40AF8AE4E00834BC9B2.

Pendiente la prueba independiente en Windows limpio indicada en Windows_Beta.txt. Se requiere el informe de Verify_Windows.bat y el resultado manual de apertura, navegación y reapertura de un proyecto. El entorno de compilación aislado comparte el sistema operativo del equipo de desarrollo. Queda pendiente la aceptación de la RC 2D antes de pasar a 3D.
