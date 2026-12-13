# EchoDZPRO v0.49 RC1 para evaluación 2D

La candidata se distribuye para pruebas en una carpeta independiente. Conservar la instalación v0.48 y trabajar con copias de los proyectos. El ejecutable informa 0.49. Los nombres del ZIP y el registro de cambios identifican la revisión RC1.

## Verificación del paquete de Windows

- Ejecución local en Windows 10.0.26300.10253. Compilación con Python 3.13.5 x64 y PyInstaller 6.12.0, entorno aislado sin descargas. No se incluyeron las adquisiciones de campo.
- EchoDZPRO_v0_49_RC1_Windows_x64.zip contiene 1022 archivos y ocupa 151348402 bytes. SHA-256 6b9f16b2afb3bcc46f2afa469fcc87a32590f9570af0bd69d0bfd33c6952bbab. Se comprobó el CRC de cada entrada antes de extraer el paquete a una ruta con espacios.
- Demo049/Comprobar.bat pasó desde el ZIP extraído. Comprueba el inventario, pasabanda, UTM 18S, GeoTIFF, guardado y lectura de un preset, máscara de batimetría, apertura del comparador y ciclo de ventana Qt. También lee 512 registros RSD y 128 trazas TXT sintéticos. Los cinco perfiles del proyecto de muestra se compararon antes y después de su reapertura desde Python.
- El inventario sin el ZIP externo informa reference_verified=false. Una segunda ejecución local de --check --reference con el ZIP original produjo true para 101 requisitos, 948 módulos y 31 filtros. El ZIP original se mantiene fuera de la distribución.
- tests/verify_frozen.py comparó los resúmenes JSON de los tres archivos RSD y del TXT Dickson con el lanzador del código fuente. Coincidieron los resúmenes y las huellas de entrada antes y después de la prueba. Los resúmenes no verifican cada amplitud. Véase auditoria_v0_47.md para la comparación científica por separado.
- PyInstaller advirtió sobre torch, pyqtgraph.opengl y scipy.special._cdflib. Los controles anteriores no reprodujeron fallos de importación. Esta distribución no incluye el visor 3D.

## Prueba manual de aceptación

1. Extraer el ZIP completo. Ejecutar Demo049/Comprobar.bat y conservar el informe. Abrir EchoDZPRO.exe y cargar Demo049/Demo.echo.
2. Comprobar Traditional, ClearVu, SideVu combinado y el perfil sísmico. En View > Compare RSD channels comprobar las lecturas al mover el cursor por Synthetic.RSD. El panel debe limpiarse al cambiar de canal.
3. Reordenar los archivos. Deshacer y rehacer sin perder la selección. Probar zoom en ambos ejes. Verificar la navegación del rectángulo rojo sobre una trayectoria con coordenadas válidas.
4. Aplicar el pasabanda de 100 a 700 Hz con 10 % de transición. Cambiar los parámetros sin cerrar el diálogo y comprobar que se reemplaza la misma capa. Guardar un preset y probar la comparación antes y después.
5. Sobre un reflector conocido, colocar dos anclas y pulsar Enter para revisar la banda y Enter para aceptar. Guardar el proyecto con otro nombre y comprobar la persistencia del horizonte y la capa al reabrirlo.
6. Anotar el canal, la zona y los parámetros de cualquier diferencia. La aceptación de la v0.48 no sustituye la evaluación de RC1. El alcance provisional de SideVu, la orientación de ReflexW y los límites de batimetría se describen en auditoria_v0_49.md.

## Regresión final de fuentes

La primera ejecución con el sufijo rc1 en el campo numérico de pyproject.toml dio 868 aprobadas y un fallo de identidad de versión. El campo se normalizó a 0.49.0 sin cambios en el código del ejecutable. La segunda ejecución con Qt nativo y referencias locales terminó con 869 aprobadas, cero fallidas y cero omitidas en 169,77 s. Este informe se agregó al ZIP fuente después de construir el paquete binario.
