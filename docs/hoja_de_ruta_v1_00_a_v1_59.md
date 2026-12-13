# EchoDZPRO — Hoja de ruta revisada: RSD y Seismics

Plan v1.00–v1.59 (60 hitos). Sustituye el plan v1.00–v1.79. Referencia funcional: MATLAB v3.122, conservada sin modificaciones. Este documento es planificación, no una certificación ni una implementación.

## Alcance

RSD (Traditional, ClearVu, SideVu), Seismics (Bubbles y SEG-Y), interpretación de múltiples horizontes, procesamiento reversible, mapas, proyectos y exportaciones. GPR y Airborne Radar quedan fuera de alcance: sin lectores, menús, botones ni dependencias específicas de radar. Mantener interfaces de extensión sin implementar funcionalidades especulativas. No desarrollar 3D de producción hasta la aceptación 2D v1.49. La v1.59 es una candidata adicional, no condición para usar el programa 2D.

## Reglas permanentes

- Python + PySide6/Qt Widgets + PyQtGraph, NumPy/SciPy, pyproj/Rasterio cuando corresponda; VTK/PyVista únicamente como dependencia opcional en la fase final. Fijar versiones luego de comprobar instalación real. No introducir aceleradores hasta medir un cuello de botella.
- UI en inglés; versión en ventana y lanzador; interfaz compartida, Settings solo configuración; panel Processing con ojo, candado y ORIGINAL protegido. Controles compactos y tooltips.
- SideVu ascendente, otras vistas horizontales hacia derecha. Picking solo horizontes, uno por traza, P1–Pn; SideVu sin edición de picking. No confundir proyección batimétrica SideVu con creación de horizontes.
- Smart Picking en la ventana principal: flechas, scroll, Enter para preview/aceptar, Esc, Ctrl+Z y Ctrl+Shift+Z; navegación sin perder anclas. Datos originales inmutables, claves estables y huecos NoData.
- Mapas pequeño y grande; fallback XY si CRS desconocido; no asignar CRS/datum sin evidencia. Mantener unidades, referencias y procedencia en exportaciones.
- Separar UI, dominio, lectores, procesamiento, picking, geo, proyectos, export, jobs y tests. La escena 3D no será una dependencia de la aplicación 2D.
- Cada versión: ejecutar código real, pruebas unitarias, integración, GUI cuando corresponda y regresión acumulada. Registrar ejecutadas, fallidas y no ejecutadas; ninguna prueba omitida se considera aprobada. Las pruebas de algoritmos con fixtures no sustituyen archivos reales. Bloquear avance si hay fallas críticas o requisitos de aceptación sin cumplir; subdividir versiones si es necesario.
- Entregas ZIP reproducibles con fuente, launcher, dependencias fijadas y pruebas; no incluir archivos privados, caches ni temporales. Validación y empaquetado Windows en Windows. Mantener matriz de paridad y changelog. Los hitos no son fechas ni garantía de ausencia de errores.
- Pendientes de arranque: confirmar Qt y bibliotecas en el entorno de ejecución; recuperar archivos reales RSD de los transductores utilizados, Bubbles TXT/DAT+CSV y SEG-Y; obtener resultados MATLAB de referencia cuando sean necesarios. La auditoría no presupone que v3.122 sea correcta.
## Hitos
### Fase 1. Arquitectura y pruebas de base
| Versión | Objetivo | Criterio de aceptación |
|---|---|---|
| 1.00 | Inventario RSD y Seismics de MATLAB | Matriz de paridad por herramienta, módulo y prueba; estados implementado, defectuoso, pendiente y excluido. |
| 1.01 | Entorno reproducible y prueba gráfica Qt | Instalar dependencias fijadas; ejecutar pytest y pruebas Qt de ventana, teclado, ratón, render 2D y cierre. Probar empaquetado mínimo en Windows cuando haya acceso. |
| 1.02 | Modelo de datos y unidades | Amplitudes fuente de solo lectura, claves fuente/registro estables, tiempo, distancia, profundidad, coordenadas nativas y NoData explícitos. |
| 1.03 | Lectores, archivos grandes y caché | Registro de formatos, lectura por bloques, memmap donde proceda, presupuesto de RAM/SSD, errores y cancelación. |
| 1.04 | Modelo universal Multiple Picking | P1–Pn, un valor por traza, color, nombre, rol, visibilidad, bloqueo, procedencia, incertidumbre y huecos; P1 batimétrico protegido; SideVu sin picking. |
| 1.05 | Proyectos y comandos Undo/Redo | Esquema versionado, escritura atómica, reubicación de fuentes, historial acotado y aislamiento de perfiles; operaciones fallidas no cambian estado. |
| 1.06 | Interfaz principal y acciones comunes | Qt Widgets, inglés, versión visible, barra compacta, docks, acciones únicas y habilitación por modalidad; solo RSD y Seismics. |
| 1.07 | Visor 2D y navegación | PyQtGraph, ejes y unidades explícitos, viewport, flechas, scroll, Stretch H/V, orientación por modalidad y render sin alterar datos. |
| 1.07.1 | Compatibilidad Windows | Validar metadatos de fuente y cierre automatizado de Qt. |\n| 1.07.2 | Rediseño compacto SonarDZPRO | Selector dinámico, Picking compacto, barra lateral, slider y reserva de mapa; validar layout y acciones en Qt. |\n| 1.08 | Motor de capas y georreferenciación base | Original protegido, parámetros tipados, ojo/candado, orden reversible; CRS explícito y fallback XY nativo; tests con datos sintéticos. |
| 1.09 | Auditoría del núcleo | Flujo sintético importar→visualizar→editar horizonte→filtrar→guardar→reabrir; pruebas GUI, regresión, cancelación y cierre. |
### Fase 2. RSD Sonar
| Versión | Objetivo | Criterio de aceptación |
|---|---|---|
| 1.10 | Lector Garmin RSD e índices | Contrastar registros con lector MATLAB y archivos reales; detectar truncado, canales desconocidos y límites sin modificar fuente. |
| 1.11 | Decodificación multicanal | Amplitudes, pings, tiempos, transductores, rangos, GPS y profundidad; validar sincronización entre canales. |
| 1.12 | Traditional | Ejes, paletas, contraste, orientación horizontal, zoom, profundidad y lectura de valores. |
| 1.13 | ClearVu | Geometría propia y sincronización con mapa; orientación horizontal; validar contra registros reales. |
| 1.14 | SideVu | Babor/estribor, orientación ascendente, rango oblicuo, agua central; no habilitar herramientas de horizontes. |
| 1.15 | Proyectos RSD y mapa | Multiarchivo, perfiles activos, mapa pequeño/grande, rectángulo de viewport, marcadores y GPS; offline usable. |
| 1.16 | Mediciones sonar | AB, profundidad puntual, altura por sombra; comprobar geometría, supuestos y unidades. |
| 1.17 | Picking RSD múltiple y fondo | Auto/manual en Traditional y ClearVu, P1 protegido, P2–Pn, Smart Picking integrado y huecos; no activar SideVu. |
| 1.18 | Proyección SideVu y exportaciones RSD | Planta auto/manual/DEM si disponible y validado, PNG, KMZ, GeoTIFF, GPS SHP/KMZ; NoData transparente; registrar cualquier método aún pendiente. |
| 1.19 | Auditoría RSD | Archivos Garmin reales de distintas modalidades, coherencia GPS y profundidad, exportaciones leídas de vuelta, controles GUI y regresión. |
### Fase 3. Seismics: lectores y visor
| Versión | Objetivo | Criterio de aceptación |
|---|---|---|
| 1.20 | Lector Bubbles TXT | Encabezados, Float32 hexadecimal, coordenadas, tiempos y Z si existe; fixtures válidos e inválidos. |
| 1.21 | Lector Bubbles DAT + CSV | Dimensiones, endian, asociación GPS y registros perdidos; comparación con referencias. |
| 1.22 | SEG-Y importación | Formatos soportados, endian, intervalos, escala de coordenadas y unidades; detectar datos no sísmicos o ambiguos. |
| 1.23 | Visor sísmico | TWT ms y profundidad modelada m, velocidades agua/sedimento, contraste, paletas y Stretch H/V; ejes coherentes. |
| 1.24 | Perfiles múltiples y Location Map | Cambio de perfil, tracks, rectángulo visible y posición del cursor sin mezclar estados. |
| 1.25 | Cut | Corte original o filtrado con correspondencia explícita; conservar claves, picking, QC y GPS; Undo/Redo. |
| 1.26 (0.26) | Merge | Migrar el flujo original SonarDZPRO v3.122: selección de perfiles e intervalo en mapa, continuidad espacial/UTC, exportación y archivo de picking; sin Flip por instrucción del usuario. |
| 1.27 | Filtros 1D | DC, dewow, pasabanda y catálogo auditado; respuestas, fase, unidades, casos extremos y bordes. |
| 1.28 | Ganancias y panel de capas | AGC RMS, exponencial, potencial, normalización RMS y gradiente por distancia según el catálogo implementado de MATLAB; parámetros, capas, bloqueo y Paste filters from. Ganancia manual no implementada en la referencia; no añadir sin autorización. |
| 1.29 | Auditoría Seismics básica | Archivos reales Bubbles y SEG-Y, navegación y filtros; regresión de RSD y pruebas de lectura. |
### Fase 4. Interpretación y procesamiento avanzado
| Versión | Objetivo | Criterio de aceptación |
|---|---|---|
| 1.30 | Picking manual universal | P1–Pn, edición en vista principal, trazas originales, protección P1 y cambios de escala; RSD compatible. |
| 1.31 | Smart Picking universal | Anclas, preview, Enter/Esc, flechas, scroll, Ctrl+Z/Ctrl+Shift+Z; sin diálogo modal ni extrapolación automática. Reabrir la comparación científica antes de 1.49 debido a la diferencia observada por el usuario. |
| 1.32 | Picking Manager y guardado | Guardar/cargar individual y conjunto, gestionar nombres, colores, roles, visibilidad y bloqueos; rechazar fuente incompatible. |
| 1.33 | Filtros por horizontes | Mute Above/Below/Between/Reflection Band y Flatten reversible; referencias congeladas y tratamiento de cruces y huecos. |
| 1.34 | Quality Control y edición de trazas | Trazas débiles/saturadas, selección por ejemplo, exclusión reversible, máscaras y undo/redo. |
| 1.35 | Filtros 2D | Background removal, trace mixing, mediana y catálogo auditado; verificar bordes y equivalencia por bloques. |
| 1.36 | Deconvolución y filtros avanzados | Spiking/predictive y demás del inventario; regularización y pruebas sobre señales conocidas; no copiar parámetros sin validar. |
| 1.37 | Migración sísmica | Kirchhoff y métodos inventariados con modelo de velocidad y geometría explícitos; hipérbolas sintéticas y controles físicos. |
| 1.38 | Anotaciones y herramientas compartidas | POI, waypoints, Brush, Eraser, Clear All, mediciones y mapas; persistencia por fuente y traza. |
| 1.39 | Auditoría de interpretación y filtros | Pruebas de flujos reales RSD y Seismics; interacciones, historial, preservación de datos y comparación científica. |
### Fase 5. Estabilidad, exportación y primera versión 2D
| Versión | Objetivo | Criterio de aceptación |
|---|---|---|
| 1.40 | Exportación sísmica y GIS | PNG, GPS SHP/KMZ, SEG-Y original/filtrado, horizontes CSV/MAT/SHP; verificar relectura, unidades, coordenadas y NoData. |
| 1.41 | Fuera de alcance | El trabajo comienza con proyectos y pickings nuevos de EchoDZPRO. |
| 1.42 | Procesamiento fuera de RAM | Bloques con halos correctos, caché SSD y presupuesto configurable; filtros globales con estrategia específica. |
| 1.43 | Rendimiento 2D | Medir RAM, tiempos y latencia con archivos reales grandes; no reducir resolución de productos científicos. |
| 1.44 | Procesos en segundo plano | Progreso, cancelación, cierre de ventana y manejo de errores sin dejar workers vivos ni alterar el proyecto. |
| 1.45 | Recuperación y robustez | Archivos corruptos, falta de disco, rutas cambiadas, offline, autosave, rollback y reapertura; no ejecutar código de proyectos. |
| 1.46 | Auditoría GUI completa | Atajos, mouse, modos, redimensionado, diálogos, cierres y alternancia de perfiles; pruebas Qt y Windows. |
| 1.47 | Paridad científica y aceptación | Matriz RSD/Seismics frente a MATLAB, casos físicos independientes y archivos reales; documentar diferencias y bloquear pérdidas críticas. |
| 1.48 | Empaquetado Windows 2D y beta | Construcción en Windows, prueba en equipo limpio, licencias, sin MATLAB Runtime ni Python instalado por separado; corregir fallos. |
| 1.49 | Release Candidate 2D | Solo RSD y Seismics; entregar ZIP fuente y distribución Windows si pasa aceptación; congelar base 2D antes de 3D. |
### Fase 6. Visualizador 3D opcional y distribución final
| Versión | Objetivo | Criterio de aceptación |
|---|---|---|
| 1.50 | Motor VTK y capa de integración | Prototipo render y cierre real, escena desacoplada de GUI 2D, origen local, presupuesto de geometría y cámara Google Earth. |
| 1.51 | DEM y basemap | Copernicus, texturas, opacidad, caché, NoData y fallback sin internet; datum vertical explícito. |
| 1.52 | Referencias verticales | WGS84/EGM96/EGM2008 cuando proceda, geoides verificados, nivel de agua y bloqueo de datums desconocidos. |
| 1.53 | RSD Traditional/ClearVu 3D | Cortinas, fondo y horizontes múltiples; comprobar profundidades y posición. |
| 1.54 | SideVu 3D | Proyección en planta sobre fondo válido; no inventar elevaciones ni habilitar picking SideVu. |
| 1.55 | Seismics 3D | Cortinas originales/filtradas, referencias relativas/absolutas, escalas y conservación de discontinuidades. |
| 1.56 | Horizontes y sincronización 2D–3D | Capas independientes, colores, nombres, gaps y actualización al editar; no bloquear navegación 2D. |
| 1.57 | Superficies batimétricas y mediciones | Interpolación explícita restringida, límites, intersecciones y exportación de geometría con referencia documentada. |
| 1.58 | Auditoría 3D y regresión 2D | Cámara, memoria, cierre, escenarios con DEM y offline; repetir suite 2D completa y prueba Windows. |
| 1.59 | Release Candidate 2D + 3D | Empaquetado Windows, prueba beta, paridad y licencias; conservar RC 2D independiente si 3D no supera aceptación. |
## Puertas de calidad
v1.09 núcleo; v1.19 RSD; v1.29 Seismics básica; v1.39 interpretación; v1.49 RC 2D; v1.59 RC con 3D opcional. Si un bloque no cumple su puerta, corregir antes de pasar al siguiente. La v1.49 puede mantenerse y distribuirse aunque el visor 3D esté en desarrollo.
## Estado inicial
0/60 hitos implementados. Los lectores y algoritmos de MATLAB son referencias, no módulos Python migrados. No se ha validado esta nueva arquitectura todavía.

## Decisiones de v1.00

Nombre definitivo: EchoDZPRO. Objetivo Python 3.12 x64 (Windows), Qt Designer con archivos `.ui` editables, dependencias verificadas en v1.01. La matriz de paridad de esta entrega es el registro de requisitos. La clasificación de módulos no constituye aprobación científica. El hito 1.00 inventaría el código, no implementa lectores ni UI. El entorno de validación de v1.00 usa Python 3.13.5; comprobar Python 3.12 en v1.01.

## Ajuste de entorno v1.01.1

Por instrucción del usuario, el intérprete objetivo pasa a **Python 3.13.5 x64**. Se permite avanzar con el núcleo independiente de Qt mientras se resuelve la validación gráfica v1.01; no se da esta por aprobada. Mantener la puerta de calidad integrada v1.09 y los demás hitos.

## Estado v1.02

v1.00 inventario verificado; v1.01/v1.01.1 entorno científico operativo, aceptación Qt pendiente; v1.02 modelo científico en memoria implementado y validado con fixtures, sin validar lectores ni adquisición. La siguiente etapa prevista sigue siendo v1.03. Mantener abierta la deuda gráfica hasta su comprobación real.

## Estado v1.03

Infraestructura de preflight, bloques, mapeo de memoria, cache y cancelación implementada y probada con fixtures sintéticos. C01/C02 siguen pendientes de aceptación integral y datos reales; Profile continúa en memoria. Qt v1.01 pendiente. Próximo hito v1.04 Multiple Picking universal.

## Estado v1.04

Modelo Multiple Picking independiente de Qt implementado: P1–Pn, P1 RSD batimétrico protegido, SideVu excluido, claves originales, procedencia e incertidumbre por pick, unidades explícitas y huecos. Pruebas con fixtures y adaptador sísmico real; RSD real probado en preflight/integridad, no en interpretación. Pendientes: geometría variable por ping, persistencia y comandos v1.05, GUI, Smart Picking y lectores de producción. Qt v1.01 sigue abierto. Próximo hito v1.05.

## Estado v1.05–v1.06

v1.05: manifiesto `.echo`, persistencia y comandos reversibles por perfil. v1.06: candidata de interfaz común con selector dinámico de canales, catálogo Picking, acciones y preflight gráfico. La v1.01 y la aceptación Qt v1.06 continúan pendientes. v1.07: visor científico y navegación.

**Requisito permanente (usuario, v1.06):** un RSD no implica presencia de Traditional, ClearVu y SideVu. Admitir cualquier subconjunto y múltiples canales de una misma modalidad, incluso frecuencias distintas o iguales. Identificar por adquisición y stream, no por modalidad ni frecuencia; conservar metadatos explícitos y no inventar canales ni frecuencias. Validar casos parciales, multicanal y canales desconocidos en v1.10–v1.14, y conservar separación de historiales por perfil.


## Estado v1.09
Auditoría integrada del núcleo ejecutada con fixture sintético en disco y regresiones de adquisiciones reales. Cancelación de proyectos, IDs en ramas descartadas, selección y cierre, validación de rutas, manejo de caché y reducción de copia en visor corregidos. Pruebas de Qt y Windows pendientes. Puerta de calidad v1.09 abierta; no declarar aceptación de la fase ni avanzar a v1.10 sin comprobar los resultados gráficos y corregir fallos críticos.


## Estado v1.10
Puerta automática v1.09 superada en Windows (329 núcleo, 25 Qt, 6 omitidas opcionales, smoke OK). Indexación RSD estricta, CLI, canales dinámicos y registros desconocidos, sin decodificación. El RSD disponible se encontró truncado; contraste de prefijo completo y copia derivada temporal, sin alterar fuente. Aceptación de adquisición completa y regresión Windows v1.10 pendientes. Próximo v1.11.

## Estado v1.11
Decodificación por pulso y metadatos de canales implementados. 368 pruebas del núcleo aprobadas; 25 Qt pendientes. Prefijo real íntegro validado a nivel binario, sin aceptar calibración acústica SideVu 3*N. Fuente original íntegra, política de sincronización, integración gráfica y aceptación científica pendientes. Próxima v1.12 Traditional.


### Comparacion de Smart Picking antes de la aceptacion 2D

Generar anclas nuevas sobre perfiles de Seismics y RSD Traditional/ClearVu. Usar el mismo intervalo, corredor, polaridad y umbral en la referencia MATLAB y EchoDZPRO. Medir desviacion del reflector, continuidad, cambios a reflectores vecinos y falsos positivos sobre trazas con huecos o senal debil. Verificar que se conserven las anclas exactas y que no haya extrapolacion. Incluir secciones con reflectores cruzados y cambios de contraste. Preservar el flujo no modal y conservar SideVu fuera del picking.


### Avance del procesamiento fuera de RAM

La apertura, la incorporacion de grabaciones y la reapertura pueden usar un directorio SSD mediante ECHODZPRO_CACHE_DIRECTORY. ECHODZPRO_MEMORY_MIB establece el presupuesto estimado de importacion. Los datos y las mascaras son temporales y de solo lectura una vez decodificados. Los proyectos conservan las rutas y las huellas de los originales.

El TXT de Dickson y los cuatro canales de 12MAR24-1523-01.RSD se validaron con 64 MiB configurados. Las huellas RSD coinciden con la lectura en RAM; las cuatro matrices y mascaras representan 587035474 bytes. El presupuesto no mide el conjunto de trabajo de Windows. El filtro global de fondo coincide con la evaluacion completa en la prueba sintetica en disco. El recorte crudo y filtrado admite almacenamiento temporal, incluso al reproducir la receta durante la reapertura. Las mascaras SEG-Y extendidas se descomprimen por bloques en modo SSD; el texto y los bits comprimidos se leen dentro del limite preexistente. Falta medir el consumo del proceso y el rendimiento en perfiles grandes.


En Windows se midio una importacion RSD por modo en procesos nuevos. Para
12MAR24-1523-01.RSD, el pico del conjunto de trabajo fue 756.9 MiB en RAM y
246.6 MiB en SSD. El tiempo de importacion fue 14.41 s y 11.05 s respectivamente.
Es una medicion local con el orden RAM primero y SSD despues, sin controlar la
cache del sistema. Los tiempos requieren repeticiones para comparar rendimiento.
Pasaron 32 pruebas de Cut, filtros espaciales y reapertura RSD, y 25 de SEG-Y y
formatos sismicos extendidos.
