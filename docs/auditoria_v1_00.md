# EchoDZPRO v1.00 — Auditoría inicial

## Referencia inspeccionada

- Archivo: SonarDZPRO_v3_122.zip
- SHA-256: `1fcd18b08c7294c5b326c0c199dcfa63a6224cd4660ede5d90a844a0abb39891`
- 948 archivos MATLAB; 111 contienen «Test» en el nombre. El recuento no equivale a pruebas ejecutadas.
- 328 declaraciones `function` detectadas en `sonarMain3122.m`.
- 101 requisitos: 99 dentro del alcance (incluida fase final 3D), 2 exclusiones.
- 31 códigos de procesamiento en la cadena `processSeismicChain217.m`, desglosados en filas F01–F31. No equivalen necesariamente a 31 filtros matemáticos independientes.
- 236 módulos vinculados directamente en la matriz. Los 712 restantes están registrados y clasificados preliminarmente; todavía requieren revisión de dependencias donde corresponda. La clasificación por nombre no es una auditoría exhaustiva de cada algoritmo.

## Hallazgos estáticos prioritarios

| ID | Evidencia | Decisión |
|---|---|---|
| P03 | `pickingToolbar398.m` líneas 58, 243–251: callback `smartIndependent3102` llama `smartHorizonDialog3102`. Este último declara `WindowStyle` modal (línea 6) y `uiwait(f)` (línea 26). | Smart Picking inline, sin diálogos modales; probar navegación durante interpretación. |
| R12 | `pickingToolbar398.m` limita la visibilidad del sexto botón al caso `seis`, aunque `smartHorizonAcoustic3102.m` tiene lógica RSD. | No asumir integración completa de Smart Picking RSD; probar Traditional/ClearVu. |
| S16 | El `switch` de `processSeismicChain217.m` no contiene los tipos spiking/predictive. | Tratar deconvolución como funcionalidad pendiente de verificación/implementación científica, no copiar Radar por defecto. |
| P06 | `pickingFilter3103.m` contiene `flatten` y `pickingFlattenPreview3103.m` ofrece vista previa. | Distinguir preview de una capa permanente; preservar TWT original. |
| R17 | `rsdMultiPicking3100.m` impide `put` y `edit` en SideVu; `pickingToolbar398.m` deshabilita controles. | Mantener la prohibición también en el dominio Python, sin impedir proyección batimétrica. |
| S06/S07 | Existe `seismicArchive3105.m` para archivo complementario de interpretaciones. | Integrar correspondencia y persistencia con corte/fusión. |

Son observaciones de código fuente, no reproducciones de errores ejecutando MATLAB.

## Estados

`presente_no_validado`: módulo encontrado; no implica funcionamiento comprobado. `defecto_o_brecha_estatica`: evidencia de discrepancia con el flujo objetivo. `pendiente_en_referencia`: implementación no localizada en el motor de referencia. `excluido`: radar fuera de alcance. Todas las funcionalidades Python del visor se mantienen pendientes en v1.00.

Clasificación preliminar de archivos: 374 comunes/revisar dependencias; 216 fase final 3D; 178 candidatos a exclusión de Radar; 150 candidatos Seismics; 30 candidatos RSD. Los archivos compartidos pueden contener ramas de radar: no copiar automáticamente módulos completos.

## Pruebas ejecutadas

Python 3.13.5 (Linux): `python -m unittest discover -s tests -v`, con referencia original mediante `ECHODZPRO_MATLAB_REFERENCE`: **8/8 aprobadas**. Se verificaron identidad de versión, integridad de la matriz, alcance, catálogo de procesamiento, hallazgos, lanzador, rechazo de referencia incorrecta y SHA-256 de los 948 módulos. También se ejecutó el lanzador `--check --reference` satisfactoriamente.

No se ejecutó MATLAB, Python 3.12 en Windows, Qt, filtros científicos ni lectores RSD/Seismics. PySide6 y PyQtGraph no están instalados en el entorno de esta etapa. Se necesitan archivos de adquisición reales para validar lectores y resultados científicos en fases posteriores. La versión no contiene datos privados, código MATLAB ni dependencias 3D.

## Decisiones arquitectónicas

- Python 3.12 x64 como objetivo Windows. Dependencias aisladas y fijadas a versiones probadas en v1.01.
- Qt Designer `.ui` para disposición visual; controladores y motores separados. No se generaron archivos UI aún.
- Identidad de traza y unidades nativas conservadas; amplitudes originales inmutables.
- Herramientas compartidas, con capacidades explícitas por modalidad; no activar funciones no implementadas.
- Pruebas acumulativas, con evidencia real y estados pendientes explícitos; fase 3D opcional posterior a la candidata 2D.
