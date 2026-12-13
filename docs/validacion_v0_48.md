# v0.48 — beta Windows x64

Se ejecutaron 862 pruebas acumuladas sin omisiones en 210,10 s en el entorno de desarrollo. La compilación se hizo aparte con Python 3.13.5 y PyInstaller 6.12.0. Se corrigieron omisiones de numpy._core._exceptions y scipy._cyutility. El script de compilación y el flujo CI comparten la configuración. El flujo remoto no se ejecutó.

En Windows 10.0.26300.10253 el ejecutable verificó el inventario de 101 requisitos, 948 módulos y 31 filtros sin requerir el ZIP MATLAB. Pasaron el pasabanda, la proyección UTM 18S, la relectura GeoTIFF y el ciclo de apertura y cierre de Qt. El mismo verificador pasó desde la copia extraída del ZIP con PATH limitado a Windows. Los resúmenes JSON de los tres RSD y del TXT de Dickson coincidieron con el lanzador Python mediante tests/verify_frozen.py. Se conservaron los hashes de entrada. El resumen RSD cubre metadatos e índices.

El ZIP binario contiene 1015 archivos y ocupa 160906756 bytes. Su SHA-256 es 77AE6D1426ADA02144C107C83A171DC415073AAFFF05B40AF8AE4E00834BC9B2.

## Validación independiente aceptada el 13 de diciembre de 2026

El informe externo informe-18420.txt corresponde a EchoDZPRO 0.48 en Windows 10.0.19044.3086. El usuario confirmó que el equipo no tenía Python ni MATLAB y que pudo realizar todas las operaciones consultadas, incluidas la apertura de archivos reales, la aplicación de filtros y el guardado y reapertura de proyectos. La prueba manual se registra como confirmación del usuario.

El verificador informó PASS para inventario, pasabanda, UTM 18S, GeoTIFF y arranque gráfico. Las huellas SHA-256 de ambos archivos sintéticos coinciden con las del kit local. Se leyeron 512 registros RSD en cuatro canales sin registros desconocidos y 128 trazas TXT de 256 muestras a 8000 Hz sin rechazos. El indicador reference_verified=false corresponde al chequeo de inventario sin el ZIP MATLAB externo.

Se cierra la prueba de la beta en el segundo equipo. La aceptación de la candidata 2D requiere revisar por separado la evidencia de los requisitos y los límites científicos antes de iniciar 3D.
